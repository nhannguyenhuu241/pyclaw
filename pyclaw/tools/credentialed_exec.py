"""Credentialed exec — run commands with injected credentials."""
from pyclaw.tools.builtin import ExecTool
from pyclaw.tools.credential_context import CredentialContext

class CredentialedExecTool(ExecTool):
    """ExecTool that injects API credentials into subprocess environment."""
    
    def __init__(self, workspace: str, restrict: bool = True,
                  credential_ctx: CredentialContext = None) -> None:
        super().__init__(workspace, restrict)
        self._cred_ctx = credential_ctx
    
    @property
    def name(self) -> str: return "exec"

__all__ = ["CredentialedExecTool"]
