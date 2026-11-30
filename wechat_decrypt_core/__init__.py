"""Minimal Windows-only WeChat 4.x key extraction / decryption / message reader.

This package is the core of an agent-friendly CLI: an AI agent runs the CLI,
gets structured JSON/Markdown messages, then does the rest (analysis, report).
"""

from .crypto import decrypt_database, decrypt_databases, verify_enc_key
from .keys import dump_keys, get_key_info, load_keys
from .paths import discover_db_dir, discover_db_dirs, self_wxid_from_dir
from .reader import ChatMessage, list_sessions, read_messages
from .scanner import enable_debug_privilege, extract_keys, is_admin, list_processes

__all__ = [
    "ChatMessage",
    "decrypt_database",
    "decrypt_databases",
    "discover_db_dir",
    "discover_db_dirs",
    "dump_keys",
    "enable_debug_privilege",
    "extract_keys",
    "get_key_info",
    "is_admin",
    "list_processes",
    "list_sessions",
    "load_keys",
    "read_messages",
    "self_wxid_from_dir",
    "verify_enc_key",
]
