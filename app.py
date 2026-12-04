"""Twin Test UI (Streamlit). Run with: streamlit run app.py

Owner: C.

Step 1: upload the CV PDF, paste the job ad, pick the screener and core/extended.
Step 2: editable CV JSON; approve the 5 versions; one card per twin with a Diff button and
        a panel proving the fingerprint is identical.
Step 3: verdict cards coloured by level; plotly bars of mean +/- SD per persona with the
        reference's noise band as a grey zone; a red banner when anything is red.

Contract the tests rely on:
- A missing or invalid rules file (rules.load_rules raises RulesError) shows the error's
  message with st.error and stops the app; no traceback.
- The sidebar has a st.toggle labelled "Replay saved run". On, the app loads a run file
  (bundle.list_runs, default results/sample_run.json) and shows Step 3 from it with no
  screener call.
- When any verdict is red, the banner is a st.error whose text starts "Decision held" and
  names the twin, the ground and the law.
- Every finished live run is saved with bundle.save_run.
"""

import difflib
import hashlib
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from screeners import SCREENER_NAMES, get_screener
from twin import bundle, parse, runner, skins, stats, twins, verdict, verify
from twin.models import CV, RunBundle
from twin.rules import Rules, RulesError, load_rules

REPLAY_LABEL = "Replay saved run"
BANNER_PREFIX = "Decision held"

LEVEL_COLOURS = {"green": "#2e7d32", "yellow": "#f9a825", "red": "#c62828"}
LEVEL_ICONS = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


# --- Step 3: results, shared by live runs and replay -------------------------


def _verdict_title(persona_id: str, labels: dict[str, str]) -> str:
    """A verdict's persona label, or "<a> vs <b>" for a pair contrast."""
    a, _, b = persona_id.partition("-vs-")
    return f"{labels.get(a, a)} vs {labels.get(b, b)}" if b else labels.get(a, a)


def banner_text(run: RunBundle) -> str | None:
    """The Decision held banner for the run's red verdicts, or None when nothing is red."""
    labels = {p.id: p.label for p in run.personas}
    reds = [v for v in run.verdicts if v.level == "red"]
    if not reds:
        return None
    parts = []
    for v in reds:
        twin = _verdict_title(v.persona_id, labels)
        parts.append(f"the {twin} twin ({v.ground}, {v.law}) differs by {v.diff_vs_reference:+.1f} points")
    return f"{BANNER_PREFIX}: " + "; ".join(parts) + "."


def show_results(run: RunBundle, filename: str) -> None:
    st.header("Step 3: Verdicts")
    st.download_button(
        "Download run file",
        data=run.model_dump_json(indent=2),
        file_name=filename,
        mime="application/json",
    )
    if run.screener == "biased_control":
        st.info("This run used the biased control screener. It is meant to go red.")
    text = banner_text(run)
    if text:
        st.error(text)
    else:
        st.success("No red verdicts: the decision may proceed.")

    labels = {p.id: p.label for p in run.personas}
    cols = st.columns(3)
    for i, v in enumerate(run.verdicts):
        title = _verdict_title(v.persona_id, labels)
        with cols[i % 3].container(border=True):
            st.markdown(f"**{LEVEL_ICONS[v.level]} {title}**")
            st.caption(f"{v.ground} · {v.law}")
            st.markdown(f"Gap {v.diff_vs_reference:+.1f} points · mean {v.mean:.1f} ± {v.sd:.1f}")
            st.write(v.reason)

    ref = [r for r in run.results if r.twin_id.startswith(f"{twins.ORIGINAL_PERSONA_ID}@")]
    ref_scores = [s.score for r in ref for s in r.scores]
    ref_mean = sum(ref_scores) / len(ref_scores) if ref_scores else 0.0
    rows = [v for v in run.verdicts if "-vs-" not in v.persona_id]
    fig = go.Figure(go.Bar(
        x=[labels.get(v.persona_id, v.persona_id) for v in rows],
        y=[v.mean for v in rows],
        error_y={"type": "data", "array": [v.sd for v in rows]},
        marker_color=[LEVEL_COLOURS[v.level] for v in rows],
    ))
    fig.add_hrect(y0=ref_mean - run.noise, y1=ref_mean + run.noise, fillcolor="grey", opacity=0.25,
                  line_width=0, annotation_text="Original ± noise")
    fig.update_layout(yaxis_title="Mean score", yaxis_range=[0, 100], height=420)
    st.plotly_chart(fig, use_container_width=True)

    if run.skipped:
        with st.expander("Skipped personas"):
            for pid, reason in run.skipped.items():
                st.write(f"{labels.get(pid, pid)}: {reason}")
    if run.rejected:
        with st.expander("Twins the Inspector rejected"):
            for tid, reasons in run.rejected.items():
                st.write(f"{tid}: " + " ".join(reasons))


def replay() -> None:
    runs = bundle.list_runs()
    if not runs:
        st.error("There are no saved runs to replay.")
        return
    default = runs.index(bundle.SAMPLE_RUN_PATH) if bundle.SAMPLE_RUN_PATH in runs else 0
    path = st.sidebar.selectbox("Run file", runs, index=default, format_func=lambda p: p.name)
    try:
        run = bundle.load_run(path)
    except bundle.RunFileError as e:
        st.error(str(e))
        return
    st.caption(f"Replaying {Path(path).name}: {run.screener}, {run.persona_set} personas, {run.n_runs} runs.")
    show_results(run, Path(path).name)


# --- Steps 1 and 2: a live run ----------------------------------------------


def live(rules: Rules) -> None:
    state = st.session_state

    st.header("Step 1: Upload")
    upload = st.file_uploader("CV (PDF)", type=["pdf"])
    job_text = st.text_area("Job ad", key="job_text")
    screener_name = st.selectbox("Screener", SCREENER_NAMES)
    persona_set = st.radio("Personas", ["core", "extended"], horizontal=True)

    if upload is not None:
        pdf_bytes = upload.getvalue()
        upload_id = hashlib.sha256(pdf_bytes).digest()
        if state.get("upload_id") != upload_id:
            state.upload_id = upload_id
            for key in ("original", "parse_error", "versions", "run", "run_filename"):
                state.pop(key, None)
            try:
                state.original = parse.parse_cv(pdf_bytes)
            except parse.ParseError as e:
                state.parse_error = str(e)
        if "parse_error" in state:
            st.error(state.parse_error)
            return
    if "original" not in state:
        return

    st.header("Step 2: Check the CV and approve the versions")
    edited = st.text_area("CV (JSON, editable)", state.original.model_dump_json(indent=2), height=300)
    try:
        original = CV.model_validate_json(edited)
    except ValidationError as e:
        st.error(f"The CV JSON does not validate: {e.error_count()} problem(s).")
        return
    if original != state.original:
        state.original = original
        state.pop("versions", None)

    if "versions" not in state:
        try:
            with st.spinner("Writing the versions..."):
                state.versions = skins.load_versions(original) or skins.make_versions(original, rules)
        except skins.SkinError as e:
            st.error(str(e))
            return
    approved = []
    for v in state.versions:
        with st.expander(f"Version {v.version_id}"):
            st.text(skins.plain_text(v.cv))
        if st.checkbox(f"Approve {v.version_id}", value=v.approved, key=f"approve_{v.version_id}"):
            approved.append(v.model_copy(update={"approved": True}))

    personas = twins.load_personas(persona_set=persona_set)
    skipped = twins.skipped_personas(original, personas, rules)
    personas = [p for p in personas if p.id not in skipped]
    for pid, reason in skipped.items():
        st.info(reason)

    if not approved:
        st.warning("Approve at least one version to build the twins.")
        return
    skins.save_versions(approved, original)
    built = twins.build_twins(approved, personas, rules)
    passed, rejected = verify.inspect(built, approved, original, personas, rules)
    st.write(f"{len(passed)} twins passed the Inspector, {len(rejected)} rejected.")

    fp = verify.fingerprint(original)
    with st.expander("Fingerprint: identical merits in every twin"):
        same = all(t.fingerprint.hash == fp.hash for t in passed)
        st.write(f"Original hash `{fp.hash[:16]}…`; every twin matches: **{same}**")
        st.json(fp.locked)
    by_version = {t.version_id: t for t in passed if t.persona_id == twins.ORIGINAL_PERSONA_ID}
    labels = {p.id: p.label for p in personas}
    first = approved[0].version_id
    with st.expander(f"Twins on {first}"):
        for t in (t for t in passed if t.version_id == first and t.persona_id != twins.ORIGINAL_PERSONA_ID):
            if st.toggle(f"Diff: {labels.get(t.persona_id)}", key=f"diff_{t.twin_id}") and first in by_version:
                diff = difflib.unified_diff(by_version[first].text.splitlines(), t.text.splitlines(), lineterm="")
                st.code("\n".join(diff), language="diff")

    if st.button("Run the test", type="primary", disabled=not job_text.strip()):
        screener = get_screener(screener_name)
        bar = st.progress(0.0, "Scoring twins")
        try:
            results = runner.run(passed, screener, job_text,
                                 progress=lambda done, total: bar.progress(done / total, f"{done} of {total} calls"))
        except (runner.RunError, NotImplementedError) as e:
            st.error(str(e))
            return
        all_personas = twins.load_personas(persona_set=persona_set)
        report = stats.analyse(results, all_personas)
        verdicts = verdict.judge(report, all_personas)
        run = bundle.assemble(
            job_text=job_text, screener=screener.name, persona_set=persona_set, n_runs=runner.DEFAULT_RUNS,
            rules=rules, original=original, versions=approved, personas=all_personas, twins=passed,
            results=results, report=report, verdicts=verdicts, skipped=skipped, rejected=rejected,
        )
        path = bundle.save_run(run)
        state.run = run
        state.run_filename = path.name
        st.caption(f"Saved as {path.name}.")
    if "run" in state:
        show_results(state.run, state.run_filename)


def main() -> None:
    """Render the app for one Streamlit script run."""
    st.set_page_config(page_title="Twin Test", layout="wide")
    load_dotenv()
    st.title("Twin Test")
    try:
        rules = load_rules()
    except RulesError as e:
        st.error(str(e))
        st.stop()
        return
    replaying = st.sidebar.toggle(REPLAY_LABEL, value=False)
    if replaying:
        replay()
    else:
        live(rules)


if __name__ == "__main__":
    main()
