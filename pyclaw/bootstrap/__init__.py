"""Bootstrap — system prompt file loading and agent seeding."""
from pyclaw.bootstrap.loader import load_system_files, get_soul, get_identity, SystemFiles
from pyclaw.bootstrap.seeder import seed_default_agent

__all__ = ["load_system_files", "get_soul", "get_identity", "SystemFiles", "seed_default_agent"]
