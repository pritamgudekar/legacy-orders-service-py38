# Checking the Python 3.8 to 3.14 transformation with the FA Test Harness
How to use the harness on this app, what to expect from a 3.8 to 3.14 transformation, and what the comparison report will and will not tell you. Delete this file before running the transformation if you do not want the transformer to read it.
Status: nothing here has been run on Python 3.14 with the harness. The expectations come from `docs/py38-legacy-notes.md` (checked by running the code on each interpreter) and from reading the code. Treat them as predictions until a report says otherwise.
## Steps
1. On this folder, with the legacy code: `analyze_and_prepare`, test creation, `approve_test_plan`, `check_aws_profile`, the VM question, `run_vm_baseline`. This records the baseline (see `docs/CHANGES-AND-STACK.md`).
2. Answer "transform now". Run the AWS Transform power yourself on a copy or a branch of this code. The harness does not run it.
3. Open the transformed code in Kiro and paste the message from `RESUME.md`. The harness resumes the job and runs `register_transformed_code`.
4. `start_transformed_validation` creates a validation job on the transformed code. The agent writes a test for every baseline scenario and saves them. Nothing is asked about test creation or plan approval.
5. The AWS profile check and the VM question are asked again. `run_vm_baseline` builds a new MicroVM image from a runtime contract generated from the transformed code, and runs the tests there.
6. `compare_transformed_results` writes `comparison/comparison-report.html`, `.md` and `.json` in the validation job folder and uploads them to S3. It reports only. It changes no code.
Needs a build of the harness that has `start_transformed_validation` and `compare_transformed_results`.
## What the transformation will probably change
| Where | Legacy usage | Likely change | Scenarios affected |
|---|---|---|---|
| `versioning.py` | `distutils.version.LooseVersion` | A replacement (for example `packaging`) | Version-gate tests; the characterization test that pins `LooseVersion("")` raising `AttributeError` |
| `plugins.py` | `imp.find_module`, `imp.load_module` | `importlib` | Plugin loading and the two plugins |
| `settings.py` | `SafeConfigParser`, `readfp` | `ConfigParser`, `read_file` | Settings and rules tests |
| `app.py` | `locale.format` | Another way to format numbers | CSV report |
| `app.py` | `pipes.quote` | `shlex.quote` | CSV filename |
| `uploads.py` | `cgi.parse_header`, `imghdr.what` | Another header parser and image sniffing | Image upload and download |
| `rules.py` | `ast.Num`, `node.n` | `ast.Constant`, `node.value` | Promo formulas |
| `tests/test_legacy_unittest.py` | `assertEquals`, `assertRegexpMatches`, `assertRaisesRegexp`, `assertDictContainsSubset`, `unittest.makeSuite` | The current names, or a rewrite | The whole file; these tests cannot run on 3.12 or later as written |
| `requirements.txt` | `psycopg2-binary==2.9.9`, `Flask==2.2.5`, `Werkzeug==2.2.3` | Newer releases | Every API scenario, through the library upgrade |
| `requirements-dev.txt` | `pytest-postgresql==5.0.0`, `pytest==7.4.4` | Newer releases | The test fixtures |
| `Dockerfile`, `.python-version` | `python:3.8-slim`, `3.8` | The 3.14 image and version | The runtime version in the report |
`Logger.warn`, `logging.warn` and `datetime.utcnow()` still run on 3.14 but print deprecation warnings.
## How the changes show up in the report
| Report entry | What it means here |
|---|---|
| `matched` | The scenario passed on 3.8 and passes on the transformed code |
| `regressed` | It passed before and fails now. Look at the `reason` (the first failing line of the test) |
| `missing` | The new suite has no test for it, for example when the transformer removed a function. Notes from the agent say why |
| `changed` | The unchanged baseline test fails on the new code and the rewritten one passes: the interface changed but the scenario is kept |
| `moved` | Paired by class and method name only, because the file or class was renamed. Confirm it is the same scenario |
| `still-failing`, `fixed` | Failed on 3.8 and still fails, or passes now |
| New scenarios | Tests that exist only in the new suite, for example for new helper functions |
| Coverage | Line coverage of both runs, per file. A file only in the baseline is a module that was removed or renamed |
| Runtime and contract | `3.8` against `3.14`, and any change to the start command, port, health path or build command |
| Headline | Behavior parity (matched out of the baseline scenarios that passed) and scenario coverage, as percentages with the counts |
## What the report will not show
- **Returned values.** Only pass or fail per scenario is compared. If `locale.format` is replaced and the CSV prints a different number but the test only checks the status code, it is `matched`.
- **Pinned legacy quirks.** The characterization tests pin `LooseVersion("")` raising `AttributeError`, `format_money(-5)` giving `$-1.95`, and a postal answer without `state` raising `KeyError`. A transformer that "fixes" them makes those tests fail. That is shown as `regressed`, and it may be an intended change. The report does not judge that.
- **Dependency versions.** The upgrade of Flask, psycopg2 and the others is not listed. Compare `requirements.txt` yourself.
- **Warnings and speed.** Deprecation warnings and run time are not compared.
- **Database behavior.** PostgreSQL is not changed by the transformation, but a driver upgrade can change error types. Only the tests' pass or fail shows it.
## If the run does not finish
If a pinned package has no build for 3.14, `pip install` fails in the MicroVM and the run ends as incomplete. The report then says `run-incomplete` and gives no parity number. Fix the requirements in the transformed code and run the validation job again.
The MicroVM runs the tests as root. PostgreSQL refuses to start as root, so the tests use the existing-server mode in `conftest.py` and `scripts/start.sh`, as for the baseline.
## Not verified
- The harness has not run this app on 3.14.
- The validation job's MicroVM run and the S3 upload of the report have been tested only with fakes for AWS, not against a real account.
