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

REPLAY_LABEL = "Replay saved run"
BANNER_PREFIX = "Decision held"


def main() -> None:
    """Render the app for one Streamlit script run."""
    raise NotImplementedError


if __name__ == "__main__":
    main()
