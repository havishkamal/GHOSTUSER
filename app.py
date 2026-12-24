"""Streamlit report UI.  Run:  streamlit run app.py"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import streamlit as st

from ghostuser.agent import MAX_STEPS, load_report
from ghostuser.checks import SuccessCheck
from ghostuser.personas import PERSONAS
from ghostuser.runner import new_run_dir
from ghostuser.safety import UnsafeURLError, UrlPolicy, is_local
from ghostuser.schema import OUTCOMES, RunReport

ROOT = Path(__file__).resolve().parent
RUNS = Path(os.environ.get("GHOSTUSER_RUNS_DIR") or ROOT / "runs")


def run_in_subprocess(args: list[str], out_dir: Path) -> None:
    """Playwright runs in its own process: its sync API clashes with Streamlit's
    event loop, notably on Windows."""
    command = [sys.executable, "-m", "ghostuser.cli", *args, "--out", str(out_dir)]
    lines: list[str] = []
    with st.status("GhostUser is using the site...", expanded=True) as status:
        with subprocess.Popen(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        ) as process:
            try:
                for line in process.stdout:
                    if line.startswith("STEP "):
                        step = json.loads(line[5:])
                        st.text(f"{step['number']}. {step['action']} -> {step['result']}")
                    else:
                        lines.append(line.rstrip())
            finally:
                if process.poll() is None:
                    process.kill()  # the user pressed Stop or changed an input
        status.update(label="Run finished", state="complete" if process.returncode < 2 else "error")
    if not (out_dir / "report.json").exists():
        st.error("The run did not produce a report.")
        st.code("\n".join(lines[-15:]) or "(no output)")


def show_report(report: RunReport, folder: Path) -> None:
    st.subheader("Report")
    headline = OUTCOMES.get(report.outcome, report.outcome)
    if report.succeeded:
        st.success(headline)
    else:
        st.error(headline)
    st.text(report.summary)

    a, b = st.columns(2)
    a.metric("Steps", f"{len(report.steps)} / {MAX_STEPS}")
    b.metric("Failure points", len(report.failures))
    st.caption(f"User type: {PERSONAS[report.persona].label}")

    st.markdown("#### Where it got stuck")
    if not report.failures:
        st.write("No failure points recorded.")
    for failure in report.failures:
        who = "measured" if failure.source == "code" else "agent's opinion"
        where = f"Step {failure.step}" if failure.step else "Start page"
        # st.text: site and model content is untrusted, never render it as markdown
        st.text(f"{where} | {failure.kind} ({who}): {failure.detail}")

    st.markdown("#### Steps")
    for step in report.steps:
        icon = "✅" if step.ok else "❌"
        flagged = not step.ok or bool(step.confusion)
        with st.expander(f"{icon} Step {step.number}", expanded=flagged):
            st.text(f"Page:   {step.url}\nAction: {step.action}\nResult: {step.result}")
            if step.reason:
                st.text(f"Agent's reason: {step.reason}")
            if step.confusion:
                st.text(f"Agent was confused: {step.confusion}")
            if (folder / step.screenshot).is_file():
                st.image(str(folder / step.screenshot))

    if report.final_screenshot and (folder / report.final_screenshot).is_file():
        st.markdown("#### Final page")
        st.text(report.final_url)
        st.image(str(folder / report.final_screenshot))
    st.download_button(
        "Download report.json", (folder / "report.json").read_bytes(), "report.json", "application/json"
    )


def main() -> None:
    st.set_page_config(page_title="GhostUser", page_icon="👻")
    st.title("👻 GhostUser")
    st.caption("An AI agent tries your task in a real browser and reports where it got stuck.")

    url = st.text_input("Website URL", "http://127.0.0.1:8000/").strip()
    task = st.text_area("Task", "Order the Blue Mug").strip()
    persona = st.radio(
        "User type", list(PERSONAS), format_func=lambda k: PERSONAS[k].label, horizontal=True
    )
    st.markdown("**Success condition** (checked by code; fill in at least one)")
    expect_text = st.text_input("Expected text on the page", "Order confirmed")
    expect_url = st.text_input("Expected URL or path", placeholder="/order/complete")
    extra = st.text_area(
        "Other sites the task may visit (one URL per line)",
        help="For example a separate login or checkout domain.",
    ).split()
    headed = st.checkbox("Show the browser window")

    external = []
    try:
        external = [u for u in [url, *extra] if u and not is_local(u)]
    except UnsafeURLError as exc:
        st.warning(str(exc))
    confirmed: list[str] = []
    if external:
        st.warning(
            "These are not on your computer. Page text is sent to Google's Gemini API, and "
            "the agent will click buttons and submit forms. Use a test environment.\n\n"
            + "\n".join(f"`{u}`" for u in external)
        )
        # A new URL list gets a new key, so an old tick never carries over.
        if st.checkbox("I own these sites or have permission to test them", key=f"ok:{external}"):
            confirmed = external

    if st.button("Run GhostUser", type="primary"):
        st.session_state.pop("folder", None)
        try:
            policy = UrlPolicy(confirmed)
            for item in [url, *extra]:
                policy.require(item)
            SuccessCheck(expect_text, expect_url)
            if not task:
                raise ValueError("Describe the task.")
        except ValueError as exc:
            st.error(str(exc))
        else:
            folder = new_run_dir(persona, RUNS)
            # "=" form: a value starting with "-" is not read as an option
            args = [f"--url={url}", f"--task={task}", f"--persona={persona}",
                    f"--expect-text={expect_text}", f"--expect-url={expect_url}"]
            args += [f"--confirm-url={u}" for u in confirmed]
            if headed:
                args.append("--headed")
            run_in_subprocess(args, folder)
            st.session_state["folder"] = str(folder)

    folder = Path(st.session_state["folder"]) if "folder" in st.session_state else None
    if folder and (folder / "report.json").is_file():
        show_report(load_report(folder), folder)


main()
