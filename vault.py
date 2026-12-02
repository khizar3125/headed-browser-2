#!/usr/bin/env python3
"""Vault CLI shim -> core.vault.main"""
import sys
sys.path.insert(0, __import__("pathlib").Path(__file__).parent.resolve())
from core.vault import main
sys.exit(main())
