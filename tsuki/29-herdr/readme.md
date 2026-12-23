
paste this

```text
Help me understand and set up Herdr. Read https://herdr.dev/agent-guide.md first, then walk me through it step by step.
```

## usage

```bash
./install-herdr.sh --path /home/wkyuu/cargo/bin/herdr --force
```

```text
  % Total    % Received % Xferd  Average Speed   Time    Time     Time  Current
                                 Dload  Upload   Total   Spent    Left  Speed
100  3085  100  3085    0     0   9862      0 --:--:-- --:--:-- --:--:--  9887

      ,ww
     wWWWWWWW_)  herdr installer
     `WWWWWW'    herdr.dev
      II  II

  > detected linux/x86_64
  > fetching latest release manifest...
  > downloading v0.7.4...
  > installed herdr to /home/wkyuu/cargo/bin/herdr/herdr

  ! /home/wkyuu/cargo/bin/herdr is not in your PATH
  add it to your shell config:

    export PATH="/home/wkyuu/cargo/bin/herdr:$PATH"


  > ready. run 'herdr' to get started.

herdr installation complete
  Binary:  /home/wkyuu/cargo/bin/herdr/herdr
  Command: /home/wkyuu/.local/bin/herdr
```

## sync config

Python 3.11+, edit `sync.config.json` and run

```bash
./sync.sh --force
```

only the marked section changes. drop `--force` if the config is new or already matches

- config lookup: `HERDR_CONFIG_PATH` -> `XDG_CONFIG_HOME` -> `~/.config/herdr/config.toml`
- no symlink targets
- backup: a private `herdr-config-backup-*` directory under the system temp directory

`terminal.kitty_graphics = false` affects **every program** on that Herdr server

`./sync.sh` won't restart Herdr. restart the server or reconnect its client, then restart Codex
