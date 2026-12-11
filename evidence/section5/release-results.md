# Section 5 Staging Results

## GitHub Actions run on 11 December 2026

Pull request #1 passed the four API checks, both Compose validations and the image smoke tests. After the merge, the run on `main` tested and deployed the same image on a temporary GitHub-hosted runner. The commit was `e78d29af91f5cdea23c74fd6e80e5f82d2fe0e29` and the image ID was `sha256:7cf67b65275da67f864681a202111d98df15750aba1b76e1c6f7ac2b499c42d5`. [Pull request](https://github.com/JEGSON/fraud-evidence-checker/pull/1) · [Pull request checks](https://github.com/JEGSON/fraud-evidence-checker/actions/runs/48804052113) · [Staging run and logs](https://github.com/JEGSON/fraud-evidence-checker/actions/runs/48804162961)

The first faulty release was blocked before build. The second passed the health check but failed the missing-channel check in staging. The deploy script restored the original image and verified all four API responses. Starting the restored worker took 1.909 s and verifying it took 0.157 s on that runner. GitHub saved the staging logs as the `section-5-staging-evidence` artifact. [Staging job](https://github.com/JEGSON/fraud-evidence-checker/actions/runs/48804162961/job/150049864370)

## Local run on 10 December 2026

The run started on 10 December 2026 at 23:39:33 London time on Darwin arm64 with Python 3.12.14, Docker Engine 29.0.1 and Docker Compose 2.40.3-desktop.1. The trigger was a manual local invocation of the script used by the GitHub Actions job. The project directory contained the Section 3 source, pinned dependencies and synthetic fixtures, with no Git repository metadata or authorised GitHub remote. No hosted workflow ran. In GitHub, the job permits pull requests and branch pushes whose branch matches the repository's actual default branch from the event. Other branch pushes skip the job. [GitHub workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)

The staging project was `fraud-evidence-section5-20261210233933` on `127.0.0.1:18081`. The original Section 3 container and image IDs matched before and after the run, and its health endpoint on port 18080 returned HTTP 200 on both checks. The Section 3 app, Dockerfile, Compose file, requirements, README and fixtures also matched their pre-run SHA-256 hashes. The two intentional regressions were produced in temporary copies and removed from the workspace after the exercise. [Source hashes](run-20261210233933/source-baseline.sha256) · [Test-copy hashes](run-20261210233933/fault-source.sha256)

For a future Git release, review the checker, API tests, Compose template and workflow in the same pull request. The workflow uses the Git commit SHA in the CI image tag. Recording that SHA alongside the verified image ID would let Lloyds trace a running release to the reviewed change and select the exact image for rollback. This local run recorded source hashes and Docker image IDs.

## Release outcomes

Docker image IDs below are local SHA-256 identifiers recorded by the run.

| Release | Recorded identifier | Observed decision and local timings |
| --- | --- | --- |
| Known-good | `sha256:125ee935a2551e8f983cee80d6414897a886c1ef38595527fdf1f5da3af65d1e` | Source contract, both Compose validations and all four exact-image smoke checks passed. The build took 2.166 s, image smoke checks took 0.675 s and staging startup took 2.017 s. The deploy script reported that there was no prior release. |
| Pre-deployment regression | Proposed tag `section5-blocked-20261210233933`. Source SHA-256 `76971529593e23da3b931bb6977dd02ebef2619c41fbc53600c297ad050a5dce`. | Health passed. The missing-channel fixture returned HTTP 200 `ready_for_review` and an empty missing list. The source check exited 1 after 0.200 s, so no image was built. The same staging container and image still passed health and the missing-channel check. |
| Staging-only regression | `sha256:007d82041d08971d640e653a3dc12fcd4af761bd01d6d912daaa15c579805eed` | The fault only activated under the staging `APP_ENV` setting. The candidate passed the source checks and all four image smoke checks. The build took 0.606 s and the smoke checks 0.784 s. In staging Compose reported Healthy after 2.095 s, but the missing-channel response failed verification after 0.211 s. |
| Rollback | Known-good image ID, verified against the running container | Compose restored the recorded image. Startup took 2.135 s and identity plus the four endpoint checks took 0.164 s. Health returned HTTP 200 and the missing case returned HTTP 200 `missing_evidence` with `transaction_channel` listed. The deploy command returned failure for the rejected promotion. |

The timings are local observations. The second build reused cached layers, so the difference in build times does not establish a speed improvement. During the staging-only replacement and rollback, probes produced 31 samples across 6.453 s, including eight health connection errors or timeouts and eight HTTP-200 business mismatches while health passed. The first unavailable sample and next healthy sample in each replacement were 0.818 s apart. These are sampled transitions, so the exact interruption duration is unknown. [Full transcript](run-20261210233933/terminal-transcript.txt) · [Staging probes](run-20261210233933/staging-probes.txt)

The CI script takes a source directory and a release tag. It validates both Compose configurations, builds one image and tests that image in a disposable container. The deploy script takes a staging project name, host port and image tag. It starts the selected local image, verifies the running image ID and runs the four endpoint checks. [How to rerun the demo](../../README.md#run-the-staging-demo-section-5) · [Scripts used for the run](release-kit/) · [Staging Compose template](release-kit/compose.staging.yaml)

## Terminal views and monitoring

Both screenshots show VS Code replaying output saved from the original local staging demonstration. Each capture is cropped to the terminal output. The run was performed on 10 December 2026 and the screenshots were captured on 11 December 2026. [Blocked promotion](run-20261210233933/blocked-release.png) · [Restored release](run-20261210233933/restored-release.png)

To display the same views from the project terminal:

```sh
clear && cat evidence/section5/run-20261210233933/blocked-release.txt
clear && cat evidence/section5/run-20261210233933/restored-release.txt
```

The first view shows the failed missing-channel assertion, blocked build and unchanged staging container. The second shows the restored image ID, the passing health response and the restored business result.

The lab used existing worker logs for HTTP status, validation outcome and server-side elapsed time. The rejected release logged HTTP 200 with `ready_for_review`, so status-only monitoring could miss this regression. Pair outcome and duration trends with a known-input business probe. Production alerts could track failed case probes, unusual outcome ratios, errors, tail latency and backlog age. The lab did not exercise production alerting. Restoring the container image repairs application code. Recovering queued jobs and stored decisions would require separate replay, reconciliation and version controls. [Rejected worker logs and rollback verification](run-20261210233933/post-deployment.txt)
