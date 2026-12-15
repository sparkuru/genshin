const vscode = require('vscode');
exports.activate = async function () {
  if (vscode.workspace.workspaceFolders?.[0]?.uri.path !== '/config') return;
  await vscode.commands.executeCommand('workbench.action.closeAuxiliaryBar');
  await vscode.commands.executeCommand('workbench.view.explorer');
  if (vscode.window.activeTextEditor) await vscode.commands.executeCommand('workbench.action.focusActiveEditorGroup');
};
