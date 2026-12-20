# S4.4 Audit Explorer — local run

Use the project `.venv` with `streamlit` and `plotly` from `requirements.txt`. Run from the repository root:

```powershell
& .\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py --server.address localhost --server.port 8501
```

Open `http://localhost:8501`. The app reads only `output/phase4_selective/demo_ready/`. It checks `metadata.json`, five Parquet hashes, schema, row counts and provenance before displaying tables. After the demo bundle is validly replaced, the cache key changes with the file hashes. If a file is missing or invalid, the page shows an error instead of research results.

To integrate new artifacts, verify each source against a team-approved handoff and create a JSON registry as described in [S4.3 data contract](./S4_3_DATA_CONTRACT.md). The exporter accepts contract-shaped Parquet for all five sources and a native S2.4 validation metrics CSV for the Model Ladder. Raw S3 conformal outputs, M3/V2 results, S4.2 strategy metrics and claim-level joins need adapters from their final approved schemas. Run the exporter only after reviewing the registry; replacement is refused by default. The app never opens source artifacts directly. Claim routing uses the source's declared `ranking_strategy`; a different selected risk strategy is labeled separately.

The current bundle is **partial/pre-Test**. Model and uncertainty ladders list their registered methods with unavailable status; the Risk–Coverage, Conformal Coverage and claim tables are empty pending verified artifacts. The slider uses 60–85% in 5-point steps and defaults to 80%. When claim rows become available, routing uses `floor(rate * n_ranked_full)` and the stored full-population rank. If only a sample of claims is exported, counts and actual automation rate refer to the full population while claim search covers only the sample. A metric KPI appears only if an approved row exists at the exact selected rate; the UI does not interpolate or derive metrics from sampled claims.

Risk–Coverage uses selective automation coverage on its X axis; Conformal Coverage is a separate interval statistic. Oracle curves are retrospective benchmarks. Dual-confidence appears only if a formal RQ2 release explicitly retains SHAP in routing. Coverage uses capped bounds and ranking uses uncapped absolute USD width. No inference, master data, model bundle or Test file is opened by the app.

Bundle hashes protect file integrity but do not independently prove scientific approval. The release flags are registry declarations; an independently reviewed Gate 3/S4.2 release record is required before presenting results as formal. This pre-Test exporter accepts validation/calibration data only. Final Test publication needs a separate approved process.
