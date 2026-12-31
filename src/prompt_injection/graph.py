# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""LangGraph workflow wiring PromptInjection's analyzer nodes."""

# Roadmap: analyzer auto-discovery and stage-as-category ordering (meta_analyzer last); respect
# requires_api_key / is_available() so analyzers are skipped or warned when unavailable.
# Roadmap: optional `prompt_injection serve` HTTP API (POST /scan, GET /results/{id}, GET /health).

from __future__ import annotations

from typing import Any

# Configure serializer warnings before LangGraph imports its serializer.
from prompt_injection import _workflow_warnings as _workflow_warnings

# isort: split

from langgraph.graph import END, START, StateGraph

from prompt_injection.dependency_inspection import inspect_dependencies
from prompt_injection.inspection_ledger import guard_analyzer_node
from prompt_injection.llm_utils import is_llm_available as is_llm_available
from prompt_injection.logging_config import get_logger
from prompt_injection.nodes.analyzers import ANALYZER_MODULES, ANALYZER_NODE_IDS, ANALYZER_NODES
from prompt_injection.nodes.build_context import build_context
from prompt_injection.nodes.finalize_inspection_ledger import finalize_inspection_ledger
from prompt_injection.nodes.meta_analyzer import meta_analyzer
from prompt_injection.nodes.report import report
from prompt_injection.nodes.resolve_input import resolve_input
from prompt_injection.state import PromptInjectionState

logger = get_logger(__name__)

# ``is_llm_available`` remains a compatibility export for callers that patched
# provider preflight here. Graph construction is deliberately credential-independent
# so requested analyzers emit explicit statuses instead of disappearing.


def create_graph():
    """Create and compile PromptInjection workflow graph."""
    workflow = StateGraph(PromptInjectionState)

    workflow.add_node("resolve_input", resolve_input)
    workflow.add_node("build_context", build_context)
    workflow.add_node(
        "inspect_dependencies", guard_analyzer_node("dependency_contents", inspect_dependencies)
    )
    workflow.add_node("meta_analyzer", meta_analyzer)
    workflow.add_node("finalize_inspection_ledger", finalize_inspection_ledger)
    workflow.add_node("report", report)

    wired_analyzers = []

    # Note: Discovery order is determined by pkgutil.iter_modules (filesystem order)
    # rather than a curated list. Since analyzers run in parallel, execution order
    # does not matter.
    for analyzer_id in ANALYZER_NODE_IDS:
        mod = ANALYZER_MODULES.get(analyzer_id)

        is_available = getattr(mod, "is_available", None)
        if callable(is_available) and not is_available():
            logger.warning("Skipping analyzer %s: is_available() returned False", analyzer_id)
            continue

        workflow.add_node(
            analyzer_id, guard_analyzer_node(analyzer_id, ANALYZER_NODES[analyzer_id])
        )
        wired_analyzers.append(analyzer_id)

    if not wired_analyzers:
        logger.warning("No analyzers were wired into the graph. Scan will produce no findings.")

    workflow.add_edge(START, "resolve_input")
    workflow.add_edge("resolve_input", "build_context")
    workflow.add_edge("build_context", "inspect_dependencies")

    for analyzer_id in wired_analyzers:
        workflow.add_edge("inspect_dependencies", analyzer_id)
        workflow.add_edge(analyzer_id, "meta_analyzer")

    workflow.add_edge("meta_analyzer", "finalize_inspection_ledger")
    workflow.add_edge("finalize_inspection_ledger", "report")
    workflow.add_edge("report", END)
    return workflow.compile()


graph = create_graph()


def __getattr__(name: str) -> Any:
    """Delegate invokable graph API when this module shadows the package export.

    Importing ``prompt_injection.graph`` directly assigns this module to the
    parent package's ``graph`` attribute (the import system sets it after
    module execution, so it cannot be restored from here). Delegating
    ``invoke``/``ainvoke``/``stream`` keeps ``prompt_injection.graph`` invokable
    in that import order; prefer ``from prompt_injection import graph`` for the
    lazy proxy instead.
    """
    if name in {"invoke", "ainvoke", "stream", "astream", "batch", "abatch"}:
        return getattr(graph, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
