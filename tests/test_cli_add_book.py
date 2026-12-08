"""Tests for the `study add-book` command."""

from unittest.mock import patch

import pytest
import yaml

from agoria.db import get_conn

SAMPLE_YAML = """\
slug: cummings-proofs
title: Proofs
author: Jay Cummings
chapters:
  - number: 1
    title: Logic
    sections:
      - number: 1
        title: Statements
        exercises: 20
"""

SAMPLE_TOC = "Proofs\nJay Cummings\n1. Logic\n  1.1 Statements\n"


class TestAddBook:
    def test_writes_yaml_file(self, invoke, study_dir):
        with patch("agoria.ai.call", return_value=SAMPLE_YAML):
            result = invoke(
                ["add-book"],
                input=SAMPLE_TOC,
                extra_env={"ANTHROPIC_API_KEY": "test-key"},
            )
        assert result.exit_code == 0
        yaml_path = study_dir / "books" / "cummings-proofs.yaml"
        assert yaml_path.exists()
        data = yaml.safe_load(yaml_path.read_text())
        assert data["slug"] == "cummings-proofs"

    def test_registers_book_in_db(self, invoke, study_dir):
        with patch("agoria.ai.call", return_value=SAMPLE_YAML):
            invoke(
                ["add-book"],
                input=SAMPLE_TOC,
                extra_env={"ANTHROPIC_API_KEY": "test-key"},
            )
        with get_conn(study_dir) as conn:
            row = conn.execute(
                "SELECT title FROM books WHERE slug = 'cummings-proofs'"
            ).fetchone()
        assert row is not None
        assert row["title"] == "Proofs"

    def test_prints_book_title_and_slug(self, invoke, study_dir):
        with patch("agoria.ai.call", return_value=SAMPLE_YAML):
            result = invoke(
                ["add-book"],
                input=SAMPLE_TOC,
                extra_env={"ANTHROPIC_API_KEY": "test-key"},
            )
        assert "Proofs" in result.output
        assert "cummings-proofs" in result.output

    def test_error_when_no_input(self, invoke, study_dir):
        with patch("agoria.ai.call", return_value=SAMPLE_YAML):
            result = invoke(
                ["add-book"],
                input="",
                extra_env={"ANTHROPIC_API_KEY": "test-key"},
            )
        assert result.exit_code != 0
        assert "No input" in result.output

    def test_error_when_ai_returns_invalid_yaml(self, invoke, study_dir):
        with patch("agoria.ai.call", return_value="this is not: valid: yaml: :::"):
            result = invoke(
                ["add-book"],
                input=SAMPLE_TOC,
                extra_env={"ANTHROPIC_API_KEY": "test-key"},
            )
        assert result.exit_code != 0

    def test_error_when_no_api_key(self, invoke, study_dir):
        result = invoke(["add-book"], input=SAMPLE_TOC, extra_env={})
        assert result.exit_code != 0
        assert "ANTHROPIC_API_KEY" in result.output
