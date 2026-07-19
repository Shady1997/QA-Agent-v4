"""
prompts_engine/registry.py (v6.2) — a thin PromptRegistry over the loader.

Centralizes prompt access with optional versioning and metadata, without
breaking the existing `loader.load(name)` API.

Resolution order for get(name, version):
  1. prompts/{name}@{version}.yaml     (explicit version file)
  2. prompts/{version}/{name}.yaml     (versioned folder)
  3. prompts/{name}.yaml               (default, current behavior)

Usage:
  from app.prompts_engine.registry import PromptRegistry
  spec = PromptRegistry.get("security_analyst")            # default
  spec = PromptRegistry.get("security_analyst", "v2")      # A/B a variant
  PromptRegistry.list()                                    # available prompts
"""
from __future__ import annotations
import os
from typing import List, Optional

from app.prompts_engine.loader import load

_PROMPTS_DIR = os.getenv("PROMPTS_DIR", "prompts")


class PromptRegistry:
    @staticmethod
    def _candidates(name: str, version: Optional[str]) -> List[str]:
        c: List[str] = []
        if version:
            c.append(f"{name}@{version}")            # loader may accept stem
            c.append(os.path.join(version, name))
        c.append(name)
        return c

    @staticmethod
    def get(name: str, version: Optional[str] = None):
        """Return a rendered-capable prompt spec (same object loader returns)."""
        last_err = None
        for stem in PromptRegistry._candidates(name, version):
            try:
                return load(stem)
            except Exception as e:  # try next candidate
                last_err = e
                continue
        # Fall back to the plain loader error for the base name.
        raise last_err or FileNotFoundError(f"prompt not found: {name}")

    @staticmethod
    def list() -> List[str]:
        try:
            return sorted(
                f[:-5] for f in os.listdir(_PROMPTS_DIR) if f.endswith(".yaml")
            )
        except Exception:
            return []
