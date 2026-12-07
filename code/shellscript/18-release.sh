#!/usr/bin/env bash
set -Eeuo pipefail

# Release template: copy this file to a project's root and adapt it before use.
# Agent adaptation checklist:
# - Inspect the project's build scripts, version and tag policy, supported
#   targets, distribution requirements, and release process. Set the constants.
# - Implement check_project_version, build_release, and smoke_test_release.
#   Verify the declared version and the extracted artifact's actual version.
# - Pin or record the toolchain, dependencies, and target as the project needs.
#   A clean Git status ignores ignored files; use an isolated checkout when build
#   inputs must be strictly limited to a particular commit.
#   For non-Git sources, replace the Git checks with an equivalent way to
#   identify and verify the exact source used for the build.
# - Adapt packaging, checksum verification, notes, metadata, and output reporting
#   together for multiple targets or formats. Include required licenses and docs.
# - Use verified changes, compatibility, upgrade steps, and prerelease status.
#   Add signatures or an SBOM only when the distribution process needs them.
# - Exercise the adapted flow and failure cases in a disposable checkout.
# The default creates local files only. If publishing is requested, explicitly
# implement remote conflict checks, review, upload, download verification, and
# retry/recovery behavior; distinguish a missing remote tag from a failed lookup,
# and never silently move a tag or replace release assets.

readonly SCRIPT_NAME=${0##*/}
readonly PROJECT_NAME='PROJECT-NAME'      # Replace with a filename-safe project name.
readonly RELEASE_TARGET='TARGET-PLATFORM' # For example, 'linux-amd64' or 'any'.
readonly TAG_PREFIX=''                    # For example, use 'v' for tags like v1.2.3.
readonly STYLE_RESET=$'\033[0m'
readonly STYLE_TITLE=$'\033[1;36m'
readonly STYLE_ERROR=$'\033[1;31m'

release_version=
notes_file=
project_root=
work_dir=
stage_dir=
artifact_dir=
output_dir=
archive_name=
bundle_name=
tag=
source_commit=
local_tag_state=
output_created=false
declare -a checksum_command=()

usage() {
	cat <<EOF
Usage: $SCRIPT_NAME --version VERSION [--notes FILE]

Build and verify a local release after adapting this template to the project.
The script must be at the root of a clean Git checkout with a committed HEAD.
FILE contains verified Markdown changes, compatibility and installation notes;
use a committed file or a file outside the checkout. Without --notes, the
generated description includes a visible TODO and must be completed manually.

Outputs: <project-root>/dist/VERSION/
  <project>-VERSION-<target>.tar.gz         Release archive
  <project>-VERSION-<target>.tar.gz.sha256  SHA-256 checksum
  release-metadata.txt                      Version, target and source commit
  release-notes.md                          Description to review and copy

This script does not create a Git tag, commit, push, install, or publish.
EOF
}

die() {
	if [[ -t 2 && -z ${NO_COLOR:-} ]]; then
		printf '%sError: %s%s\n' "$STYLE_ERROR" "$*" "$STYLE_RESET" >&2
	else
		printf 'Error: %s\n' "$*" >&2
	fi
	exit 1
}

title() {
	if [[ -t 1 && -z ${NO_COLOR:-} ]]; then
		printf '%s%s%s\n' "$STYLE_TITLE" "$*" "$STYLE_RESET"
	else
		printf '%s\n' "$*"
	fi
}

require_command() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

cleanup() {
	local status=$?

	if [[ -n $work_dir && -d $work_dir ]]; then
		rm -r -- "$work_dir" || printf 'Warning: could not remove temporary directory: %s\n' "$work_dir" >&2
	fi
	if [[ $status -ne 0 && $output_created == true ]]; then
		printf 'Warning: incomplete output remains at %s\n' "$output_dir" >&2
		printf 'Inspect the incomplete directory before removing or moving it for a retry.\n' >&2
	fi
}

parse_args() {
	while [[ $# -gt 0 ]]; do
		case "$1" in
		--version)
			[[ $# -ge 2 && -z $release_version && -n $2 ]] || die 'use --version once with a value'
			release_version=$2
			shift 2
			;;
		--notes)
			[[ $# -ge 2 && -z $notes_file && -n $2 ]] || die 'use --notes once with a file'
			notes_file=$2
			shift 2
			;;
		--help | -h)
			usage
			exit 0
			;;
		*)
			die "unknown argument: $1"
			;;
		esac
	done

	[[ $release_version =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]] ||
		die 'provide a filename-safe --version, such as 1.2.3 or 1.2.3-rc.1'
	if [[ -n $notes_file ]]; then
		[[ -f $notes_file && -r $notes_file && -s $notes_file ]] ||
			die "notes file must be readable and nonempty: $notes_file"
	fi
}

check_configuration() {
	local script_dir
	[[ $PROJECT_NAME != 'PROJECT-NAME' && $PROJECT_NAME =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]] ||
		die 'set PROJECT_NAME to a filename-safe project name before running the template'
	[[ $RELEASE_TARGET != 'TARGET-PLATFORM' && $RELEASE_TARGET =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]] ||
		die 'set RELEASE_TARGET to a filename-safe target before running the template'

	tag="${TAG_PREFIX}${release_version}"
	git check-ref-format "refs/tags/$tag" ||
		die 'the suggested tag is invalid; check VERSION and TAG_PREFIX'

	script_dir=${BASH_SOURCE[0]%/*}
	[[ $script_dir != "${BASH_SOURCE[0]}" ]] || script_dir=.
	project_root=$(cd -- "$script_dir" && pwd -P)
	output_dir="$project_root/dist/$release_version"
	[[ ! -L $project_root/dist ]] || die "output parent must not be a symlink: $project_root/dist"
	[[ ! -e $project_root/dist || -d $project_root/dist ]] || die "output parent is not a directory: $project_root/dist"
	[[ ! -e $output_dir && ! -L $output_dir ]] || die "output directory already exists: $output_dir"
	bundle_name="${PROJECT_NAME}-${release_version}-${RELEASE_TARGET}"
	archive_name="${bundle_name}.tar.gz"
}

select_checksum_command() {
	if command -v sha256sum >/dev/null 2>&1; then
		checksum_command=(sha256sum)
	elif command -v shasum >/dev/null 2>&1; then
		checksum_command=(shasum -a 256)
	else
		die 'required command not found: sha256sum or shasum'
	fi
}

check_source_state() {
	local current_commit
	current_commit=$(git -C "$project_root" rev-parse --verify 'HEAD^{commit}') || die 'cannot read HEAD commit'
	[[ $current_commit == "$source_commit" ]] || die 'HEAD changed during the release'
	git -C "$project_root" status --porcelain=v1 --untracked-files=all >"$work_dir/git-status.txt" ||
		die 'cannot inspect Git working tree'
	if [[ -s $work_dir/git-status.txt ]]; then
		printf 'Git working tree is not clean:\n' >&2
		cat <"$work_dir/git-status.txt" >&2
		die 'use a clean checkout or resolve the listed changes before preparing a release'
	fi
}

check_local_tag() {
	local tag_commit
	if git -C "$project_root" rev-parse --verify --quiet "refs/tags/$tag" >/dev/null; then
		tag_commit=$(git -C "$project_root" rev-parse --verify "refs/tags/$tag^{commit}") ||
			die "local tag does not point to a commit: $tag"
		[[ $tag_commit == "$source_commit" ]] || die "local tag already points to another commit: $tag"
		local_tag_state='present at source commit'
	else
		local_tag_state='not created'
	fi
}

preflight_release() {
	local git_root
	git_root=$(git -C "$project_root" rev-parse --show-toplevel) || die 'project root must be a Git checkout'
	git_root=$(cd -- "$git_root" && pwd -P)
	[[ $git_root == "$project_root" ]] || die 'release.sh must be at the Git checkout root'
	source_commit=$(git -C "$project_root" rev-parse --verify 'HEAD^{commit}') || die 'a committed HEAD is required'
	check_source_state
	check_local_tag

	# A clean Git status excludes ignored files. Builds that require a strict
	# source snapshot should run from an isolated, controlled checkout instead.
	# Remote tag/release collisions must also be checked before any upload.
	printf 'Source commit: %s\nLocal tag: %s (%s)\nTarget: %s\n' \
		"$source_commit" "$tag" "$local_tag_state" "$RELEASE_TARGET"
}

check_project_version() {
	# Agent: validate release_version against the project's actual version source,
	# including relevant manifests/locks. If the version is injected at build time,
	# validate that mechanism here and check the built version in the smoke test.
	# Version edits and their rollback belong to the project's explicit workflow;
	# create the intended commit before running this template.
	printf 'Error: check_project_version is not configured; adapt it to the project first\n' >&2
	return 1
}

build_release() {
	# Agent: replace this hook with the project's actual build and test commands.
	# project_root is the script's directory; release_version and RELEASE_TARGET
	# are the intended version and target, and source_commit identifies HEAD.
	# Use pinned/recorded dependencies and toolchains where the project requires.
	# Stage distributable files under stage_dir, preserving executable modes.
	# Example shape (replace every path and command with verified project data):
	#   (cd -- "$project_root" && ./build.sh)
	#   [[ -x $project_root/BUILD-OUTPUT-PATH ]] || die 'build output missing'
	#   cp -p -- "$project_root/BUILD-OUTPUT-PATH" "$stage_dir/"
	# Include required runtime files, license and docs where appropriate. For
	# multiple targets, define a staging layout and adapt the following hooks.
	printf 'Error: build_release is not configured; adapt it to the project first\n' >&2
	return 1
}

stage_has_files() {
	find "$stage_dir" -type f -print >"$work_dir/staged-files.txt" || die 'cannot inspect staged files'
	[[ -s $work_dir/staged-files.txt ]]
}

package_release() {
	# Default: one tar.gz with a top-level project-version directory. Replace
	# this for ZIP, native installers, individual files, or multiple targets.
	# Update verification, metadata, notes, and output reporting as a unit.
	stage_has_files || die 'the build hook staged no files'

	tar -czf "$artifact_dir/$archive_name" -C "$work_dir" "$bundle_name"
	tar -tzf "$artifact_dir/$archive_name" >/dev/null || die 'archive validation failed'
	(
		cd -- "$artifact_dir"
		"${checksum_command[@]}" "$archive_name" >"$archive_name.sha256"
	)
}

smoke_test_release() {
	# Agent: $1 is the extracted package root, not the build output directory.
	# Validate required files, license, executable mode, target, and actual
	# version as appropriate; run a meaningful command or install/import test.
	# Use the target environment or emulator for cross-built artifacts. Do not
	# claim a smoke test passed when it could not be run.
	printf 'Error: smoke_test_release is not configured; adapt it to the project first\n' >&2
	return 1
}

verify_release() {
	# Agent: adapt extraction and smoke tests for each actual release format and
	# target. Checking archive structure alone does not establish runtime behavior.
	local extract_dir="$work_dir/extracted"
	(cd -- "$artifact_dir" && "${checksum_command[@]}" -c "$archive_name.sha256")
	mkdir -- "$extract_dir"
	tar -xzf "$artifact_dir/$archive_name" -C "$extract_dir"
	[[ -d $extract_dir/$bundle_name && ! -L $extract_dir/$bundle_name ]] ||
		die 'the archive does not contain the expected top-level directory'
	smoke_test_release "$extract_dir/$bundle_name"
}

write_release_notes() {
	# Agent: replace or extend this hook with facts verified for this version.
	# --notes is read as Markdown, not executed. Include actual changes, breaking
	# changes, compatibility, installation, and upgrades where applicable. Decide
	# prerelease status using the project's policy, rather than guessing here.
	local checksum
	IFS=' ' read -r checksum _ <"$artifact_dir/$archive_name.sha256"
	{
		printf '# %s %s\n\n' "$PROJECT_NAME" "$release_version"
		if [[ -n $notes_file ]]; then
			cat <"$notes_file"
			printf '\n\n'
		else
			printf '**TODO:** Add verified changes, compatibility, and installation instructions before publishing.\n\n'
		fi
		printf "Target: \`%s\`  \nSource commit: \`%s\`\n\n" "$RELEASE_TARGET" "$source_commit"
		printf '## Release assets\n\n'
		printf -- "- \`%s\`\n- \`%s.sha256\` (SHA-256 checksum)\n\n" "$archive_name" "$archive_name"
		printf 'Verify the checksum and extract the archive before use.\n\n'
		printf "SHA-256 (\`%s\`): \`%s\`\n" "$archive_name" "$checksum"
	} >"$artifact_dir/release-notes.md"
}

write_release_metadata() {
	# Agent: record verified compiler versions, image digests, and dependency lock
	# identity when the project needs stronger provenance. Do not imply bit-for-bit
	# reproducibility unless the build actually enforces and tests it.
	local checksum
	IFS=' ' read -r checksum _ <"$artifact_dir/$archive_name.sha256"
	printf 'project=%s\nversion=%s\ntag=%s\nsource_commit=%s\ntarget=%s\narchive=%s\nsha256=%s\n' \
		"$PROJECT_NAME" "$release_version" "$tag" "$source_commit" "$RELEASE_TARGET" "$archive_name" "$checksum" \
		>"$artifact_dir/release-metadata.txt"
}

publish_local_files() {
	# Generate everything in the private workspace first; never replace a
	# previous release. The exclusive mkdir also rejects a concurrent run.
	mkdir -p -- "$project_root/dist"
	mkdir -- "$output_dir" || die "cannot create output directory: $output_dir"
	output_created=true
	cp -- "$artifact_dir/$archive_name" "$artifact_dir/$archive_name.sha256" \
		"$artifact_dir/release-notes.md" "$artifact_dir/release-metadata.txt" "$output_dir/"
	(cd -- "$output_dir" && "${checksum_command[@]}" -c "$archive_name.sha256")
	output_created=false
}

print_release_info() {
	title 'Release files created locally'
	printf 'Source commit: %s\nSuggested tag: %s (%s)\nTarget: %s\nTitle: %s %s\n' \
		"$source_commit" "$tag" "$local_tag_state" "$RELEASE_TARGET" "$PROJECT_NAME" "$release_version"
	printf 'Upload: %s\nUpload: %s\n' \
		"$output_dir/$archive_name" "$output_dir/$archive_name.sha256"
	printf 'Metadata: %s\nDescription: %s\n\n' "$output_dir/release-metadata.txt" "$output_dir/release-notes.md"
	cat <"$output_dir/release-notes.md"
	printf '\nBefore publishing: review notes and prerelease status; check the remote tag and release.\n'
	printf 'Create or use the tag at source commit %s using the project workflow.\n' "$source_commit"
	printf 'After uploading: download each asset, verify its checksum, and repeat the target smoke test.\n'
	printf 'If publishing fails, inspect the existing remote tag, release, and assets before retrying.\n'
}

main() {
	parse_args "$@"
	local dependency
	for dependency in cat cp find git mkdir mktemp rm tar; do
		require_command "$dependency"
	done
	select_checksum_command
	check_configuration

	work_dir=$(mktemp -d "${TMPDIR:-/tmp}/release.XXXXXXXXXX")
	trap cleanup EXIT
	stage_dir="$work_dir/$bundle_name"
	artifact_dir="$work_dir/assets"
	mkdir -- "$stage_dir" "$artifact_dir"

	title 'Checking source and version'
	preflight_release
	check_project_version
	check_source_state
	title 'Building release'
	build_release
	check_source_state
	title 'Packaging release'
	package_release
	title 'Verifying packaged release'
	verify_release
	check_source_state
	check_local_tag
	write_release_notes
	write_release_metadata
	publish_local_files
	print_release_info
}

main "$@"
