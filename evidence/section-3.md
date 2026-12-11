# Section 3 Implementation and Evaluation

The prototype checks whether a synthetic fraud case has the evidence fields a Lloyds specialist needs before reviewing it. In the local lab it flagged a missing transaction channel, rejected malformed input and returned to service after a worker restart. These observations support a limited role for the checker as an evidence completeness check before specialist review.

## Implementation and repeatability

The Flask application accepts one JSON object at `POST /cases/check`. It checks for a case ID, a positive finite amount, a transaction channel and a review status. A complete record returns `ready_for_review`. A valid record missing a required field returns `missing_evidence` and lists the missing fields. `GET /health` reports that the service can answer a health request.

The Dockerfile packages the application with pinned Python dependencies and starts Gunicorn as non-root UID 10001. Compose defines the worker, the local port mapping and the health check. From the project directory, `docker compose up --build -d --wait` builds the image and waits for the worker to become healthy. The three synthetic fixtures are sent from the host, so another student can repeat the same checks without Azure credentials. The Python base image uses a moving tag, so rebuilding later may pull a newer base image. [Startup instructions](../README.md) · [Docker Compose documentation](https://docs.docker.com/compose/)

## Deployment and monitoring

The first deployment built the image but could not publish host port 8080 because a Java process was already listening there. A Compose override changed the local port to 18080 and kept the container port at 8080. The final compose.yaml incorporates that mapping directly. On redeployment, Compose reported the worker healthy and curl returned HTTP 200 with `{"status":"ok"}`. The original Gunicorn logs showed startup events only. After request logging was added, the worker reported HTTP status, validation outcome and elapsed time without logging case identifiers or transaction details. For example, the successful fixture took 3.206 ms in the worker and 0.008513 s from the local curl client. These are separate local measurements from one run. [Deployment screenshot](deployment.jpg) · [Log extract and deployment commands](steps-4-5.md)

## Fixture and recovery tests

| Fixture | Expected | Observed on retest | Local curl time |
| --- | --- | --- | ---: |
| `complete.json` | HTTP 200 and `ready_for_review` | HTTP 200 and `ready_for_review`, with no missing fields | 0.008513 s |
| `missing-channel.json` | HTTP 200 and `missing_evidence` for `transaction_channel` | HTTP 200 and `missing_evidence`, with `transaction_channel` listed | 0.004057 s |
| `malformed.json` | HTTP 400 with an explanatory error | HTTP 400 asking for a JSON object with `Content-Type: application/json` | 0.003087 s |

For the recovery test, curl uploaded the complete fixture at one byte per second. The worker logged that it had entered the handler. I stopped the worker while curl was still sending the body. The caller received a broken pipe with curl exit code 55 and no HTTP response. While the worker was stopped, a separate health probe failed to connect with curl exit code 7. After `docker compose up -d --wait`, health returned HTTP 200 and a fresh submission of the same fixture again returned `ready_for_review`. The restart restored service for a new request. The interrupted upload produced no result, and the test covered the upload phase only. [Test and recovery screenshot](test-and-recovery.jpg) · [Full terminal output](terminal-output.txt)

## Integration and scaling

The solid path in the diagram shows curl sending synthetic JSON directly to the Docker Compose worker and receiving its HTTP response. The dashed path proposes that the Section 2 queue deliver a case ID, evidence version and reference. A consumer would use the reference to read that version from the private evidence store, run the validation rules and commit a result for the specialist workspace. The specialist would use the result to find evidence gaps and make the review decision. [Editable workflow diagram](fraud-evidence-workflow.drawio)

With at-least-once delivery, a job can arrive again if its acknowledgement is lost after processing. A durable result keyed by `(case_id, evidence_version)` lets consumers reuse an already committed result for that version. The case ID links successive submissions, and the version distinguishes updated evidence from a duplicate delivery. The consumer should acknowledge only after committing the result, and the specialist workspace should display the current evidence version so late results cannot supersede newer ones. [Microsoft guidance on message settlement and duplicate processing](https://learn.microsoft.com/en-us/azure/service-bus-messaging/service-bus-message-loss-and-duplicates)

For the proposed queue consumer, KEDA could expose queue depth to Kubernetes Horizontal Pod Autoscaling. For example, 120 waiting jobs at an illustrative target of 30 per worker would request about four replicas, within configured limits. The target should be set from load tests and adjusted alongside the age of the oldest queued job. Docker Compose is suitable for this repeatable single-host demonstration. Kubernetes offers automatic replica management when there is a sustained queue to drain, with extra work to operate a cluster, configure queue metrics and access controls, and handle worker termination safely. The current lab measurements do not establish a production scaling target. [KEDA scaling concepts](https://keda.sh/docs/2.20/concepts/scaling-deployments/) · [Kubernetes Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)

## Evaluation for the Lloyds proposal

The results support using the checker to surface evidence gaps before specialist review. `ready_for_review` establishes that required fields passed validation. Assessing evidence accuracy and deciding how to handle the case remain specialist responsibilities. Before adopting the proposed workflow, the next integration test should verify redelivery after a result has been committed and before the queue acknowledgement, including whether an older evidence version can become visible as the current result.
