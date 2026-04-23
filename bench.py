"""Comprehensive benchmarking suite for MarkupSafe escape operations.

Supports multiple escape profiles (numeric, named, minimal), input
pattern analysis, and HTML report generation via :class:`~markupsafe.Markup`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter

# ---------------------------------------------------------------------------
# Escape profiles – alternative entity-encoding strategies that can be
# selected at benchmark time to compare throughput across formats.
# ---------------------------------------------------------------------------

ESCAPE_PROFILES: dict[str, dict[str, str]] = {
    "numeric": {
        "&": "&amp;",
        ">": "&gt;",
        "<": "&lt;",
        "'": "&#39;",
        '"': "&#34;",
    },
    "named": {
        "&": "&amp;",
        ">": "&gt;",
        "<": "&lt;",
        "'": "&apos;",
        '"': "&quot;",
    },
    "minimal": {
        "&": "&amp;",
        "<": "&lt;",
        '"': "&quot;",
    },
}

# Default benchmark scenarios (unchanged from original set, with additions
# for profiling entity-heavy inputs).
BENCHMARK_SCENARIOS: list[tuple[str, str]] = [
    ("short escape", '"<strong>Hello, World!</strong>"'),
    ("long escape", '"Hello, World!" * 1000'),
    ("short plain", '"Hello, World!"'),
    ("long plain", '"Hello, World!" * 1000'),
    ("long suffix", '"<strong>Hello, World!</strong>" + "x" * 100_000'),
    ("entity heavy", '"<a href=\\"test\\">it\'s &amp; done</a>" * 50'),
]

# ---------------------------------------------------------------------------
# Input analysis helpers
# ---------------------------------------------------------------------------


def analyze_input(s: str) -> dict[str, object]:
    """Categorise an input string by its escape characteristics.

    Uses the live :data:`~markupsafe.ESCAPE_ENTITIES` mapping from the
    native module so that results stay consistent with the active escape
    configuration.

    Returns a dict containing per-character counts, totals, the escape
    density ratio, and a human-readable category label.
    """
    from markupsafe import ESCAPE_ENTITIES

    counts: Counter[str] = Counter()
    for char in s:
        if char in ESCAPE_ENTITIES:
            counts[char] += 1

    total_escapable = sum(counts.values())
    density = total_escapable / len(s) if s else 0.0

    return {
        "char_counts": dict(counts),
        "total_escapable": total_escapable,
        "total_length": len(s),
        "escape_density": round(density, 4),
        "category": _categorize_density(density),
    }


def _categorize_density(density: float) -> str:
    """Map a numeric escape-density ratio to a human-readable label."""
    if density == 0:
        return "plain"
    if density < 0.05:
        return "mostly_plain"
    if density < 0.2:
        return "mixed"
    return "heavy_escape"


# ---------------------------------------------------------------------------
# HTML report generation (uses Markup for safe templating)
# ---------------------------------------------------------------------------


def generate_report(
    results: list[dict[str, object]],
    fmt: str = "text",
) -> str:
    """Render benchmark results as either plain text or an HTML table.

    When *fmt* is ``"html"``, the report is built using
    :class:`~markupsafe.Markup` so that scenario names and categories are
    properly escaped for safe embedding in web pages.
    """
    if fmt == "html":
        from markupsafe import Markup
        from markupsafe import escape as _esc

        rows: list[Markup] = []
        for r in results:
            name = _esc(str(r.get("name", "unknown")))
            module = _esc(str(r.get("module", "unknown")))
            analysis: dict[str, object] = r.get("analysis", {})  # type: ignore[assignment]
            category = _esc(str(analysis.get("category", "unknown")))
            density = float(analysis.get("escape_density", 0))  # type: ignore[arg-type]
            profile = _esc(str(r.get("profile", "default")))

            row = Markup(
                "<tr><td>{}</td><td>{}</td><td>{}</td>"
                "<td>{:.4f}</td><td>{}</td></tr>"
            ).format(name, module, category, density, profile)
            rows.append(row)

        table = Markup(
            "<table>\n<thead><tr>"
            "<th>Scenario</th><th>Module</th>"
            "<th>Category</th><th>Density</th><th>Profile</th>"
            "</tr></thead>\n<tbody>\n{}\n</tbody>\n</table>"
        ).format(Markup("\n").join(rows))
        return str(table)

    # Plain-text report
    header = f"{'Scenario':25s} {'Module':10s} {'Category':15s} {'Density':>8s} {'Profile'}"
    separator = "-" * len(header)
    lines = [header, separator]
    for r in results:
        name = str(r.get("name", "unknown"))
        module = str(r.get("module", "unknown"))
        analysis = r.get("analysis", {})  # type: ignore[assignment]
        category = str(analysis.get("category", "unknown"))  # type: ignore[union-attr]
        density = float(analysis.get("escape_density", 0))  # type: ignore[union-attr,arg-type]
        profile = str(r.get("profile", "default"))
        lines.append(
            f"{name:25s} {module:10s} {category:15s} {density:8.4f} {profile}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Benchmark runner
# ---------------------------------------------------------------------------


def run_benchmarks(
    scenarios: list[tuple[str, str]] | None = None,
    modules: list[str] | None = None,
    profile: str | None = None,
) -> list[dict[str, object]]:
    """Execute *pyperf timeit* for every (scenario, module) combination.

    If *profile* names a key in :data:`ESCAPE_PROFILES`, the benchmark
    setup code will reconfigure :data:`~markupsafe.ESCAPE_ENTITIES` to
    use that profile's entity mapping before timing begins.

    Returns a list of result dicts suitable for :func:`generate_report`.
    """
    if scenarios is None:
        scenarios = BENCHMARK_SCENARIOS
    if modules is None:
        modules = ["native", "speedups"]

    results: list[dict[str, object]] = []

    for name, s in scenarios:
        # Evaluate the expression so we can analyse the concrete string.
        try:
            evaluated = eval(s)  # noqa: S307
            analysis = analyze_input(evaluated)
        except Exception:
            analysis = {"category": "unknown", "escape_density": 0}

        for mod in modules:
            setup_lines = [
                "import markupsafe",
                f"from markupsafe._{mod} import _escape_inner",
                "markupsafe._escape_inner = _escape_inner",
                "from markupsafe import escape",
                f"s = {s}",
            ]

            if profile and profile in ESCAPE_PROFILES:
                profile_entities = ESCAPE_PROFILES[profile]
                setup_lines.insert(
                    2,
                    "from markupsafe._native import ESCAPE_ENTITIES; "
                    "ESCAPE_ENTITIES.clear(); "
                    f"ESCAPE_ENTITIES.update({profile_entities!r})",
                )

            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pyperf",
                    "timeit",
                    "--name",
                    f"{name} {mod}",
                    "-s",
                    "\n".join(setup_lines),
                    "escape(s)",
                ]
            )

            results.append(
                {
                    "name": name,
                    "module": mod,
                    "analysis": analysis,
                    "profile": profile or "default",
                }
            )

    return results


# ---------------------------------------------------------------------------
# CLI entry-point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="MarkupSafe Benchmark Suite",
    )
    parser.add_argument(
        "--profile",
        choices=list(ESCAPE_PROFILES.keys()),
        default=None,
        help="Escape profile to use during benchmarking",
    )
    parser.add_argument(
        "--report",
        choices=["text", "html"],
        default=None,
        help="Generate a report in the specified format after benchmarking",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Only analyse inputs without running benchmarks",
    )
    args = parser.parse_args()

    if args.analyze_only:
        for scenario_name, scenario_expr in BENCHMARK_SCENARIOS:
            evaluated_str = eval(scenario_expr)  # noqa: S307
            info = analyze_input(evaluated_str)
            print(f"{scenario_name}: {info}")
    else:
        bench_results = run_benchmarks(profile=args.profile)
        if args.report:
            print(generate_report(bench_results, fmt=args.report))

