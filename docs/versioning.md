# Abstract
This document describes versions assignment approach used in project.

Aims of this approach are:
* Provide clean versions familiar to all without extra intrications.
* Allow best observable combination of human effort and CI/CD powers.
* Match requirements and limitations of underlying software (such as helm or OCI image tag constraints).
* Provide sufficient room for versions branching when implementing hotfixes or long maintenance releases.
* Provide automated version increments via CI, while keeping procedure unbound from CI job counters, thus allowing batch releases via single workflow if needed.
* Keep git monorepository (which is the case) free of endless long tags holding not just versions but artifact types and names as well, while still preserving "artifact version => git commit" traceability.


# Summary
* Same versioning approach applies to all artifacts produced - both application images and helm charts.
* We use custom versioning approach, intensionally compatible with both OCI image tags AND `semver`.
* When confused - versions precedence can be evaluated via [semver](https://semver.org).
* Version string 2.3.4 (three numbers, two dots) - is the default and desirable view. Other semver-compatible forms may be introduced in future.
* Other forms of version string are not acceptable. No git hashes, no other hashes. Versions only used for storing unique assigned component evolution descriptor. Well known mappings like 1.2.3-sha123abc forbidden. Characters are limited to ones specified by "semver" except "+", which is explicitly banned because it is not allowed for OCI image tags.
* We preserve current state (like what is the latest minor version assigned to service1 with major == X) via OCI images, pushed into repository dedicated to versions exclusively. By leveraging very same mechanism as for storing artifacts themselves we avoid maintaining database or intricate git refs.
* Custom attestation called "https://tilinin.com/provenance" is used. It should contain minimal set of SCM parameters to track "image - source code connection". This is to be added via `cosign attest`. This may evolve to full-blown provenance attestation later.
* If any of operations described here induce developers inconvenience or otherwise harm productive software logistics - these situations will be individually examined and systematically fixed. Changes will be reflected in this document.


# Security
* Exclusive CI access to version images to be implemented via authentication and ACL features of the registry distribution.
* OCI image tags overwrite policy depends on repository:
  - textbook-project/ - **forbidden**.
  - textbook-charts/  - **forbidden**.
  - versions/         - allowed for CI account only.
  - dev/              - allowed for all (risk of potential overwrites - accepted).
  - other             - out of scope of this document.


# Applicability
* Version policies enforcement depending on repository:
  - textbook-project/ - **mandatory**.
  - textbook-charts/  - **mandatory**.
  - versions/         - **N/A**.
  - dev/              - **desirable**.
  - others/           - out of scope of this document.

  NOTE: `versions/` repo is not engaged in promotion and never manifests itself outside of CI processes. Implementation implies explicit semver non-compliance for image tags in versions/ repo.


# Branch naming conventions
## Main branch
Main branch will be `master`.

## Feature branches
No special requirements apply, it is desirable, however, to include information that points to ticket if one exists.

## Release/hotfix branching
### Naming
The only option is `release/<artifact_type>/<artifact_name>/<semantic_version>/branch-name`. Note that `hotfix/xxxx` definition is intensionally omitted, we treat even single patch as release maintenance.

Examples:
* release/service/workhorse/2.6.0/text-field-processing
* release/chart/workhorse/0.1.0/add-extra-value

The `<semantic_version>` field records the exact `major.minor.0` version of the artifact at the point the release branch was cut (main/feature branches only ever produce `.0` patches, so this is always accurate provenance). The trailing `.0` is informational only — it is not read or used by the version-assignment algorithm, which derives the working `major.minor` prefix from this field and always computes the real patch number from the `versions/services/<name>:<major.minor>` counter (starting at `1` for a branch's first release build).

### Back-merging
Generally if release branch is needed it is assumed that its code has been noticeably diverged from current trunk so back-merging "AS IS" is explicitly denied. If absolutely required from productivity standpoint - must be done using cherry-picks with special attention to version.txt/Chart.yaml files in every particular case. Such a back-merge to be done by senior/lead staff only.

# Version parts
* Predefined places in repository contain the current major version for each component, written in full **MAJOR.0.0** form (e.g. `4.0.0`, `5.0.0`, `6.0.0`). Human developers are responsible for keeping these files up to date based on milestone, architectural, or management decisions. This applies uniformly to both services and charts; there is no in-place stripping of the file. For charts, the full triplet is strictly required — a bare major like `4` fails `helm lint` and blocks the most basic local test loop. Services follow the same form for consistency. Depending on artifact type, files are:
  - For microservices: `services/<service_name>/version.txt`, e.g. `services/workhorse/version.txt`.
  - For helm charts: `deployment/charts/<chart_name>/Chart.yaml`.
* CI extracts and uses only the major number internally (e.g. **3.0.0** yields major **3**, used as the `versions/services/<name>:<major>` image tag key). The file on disk always remains **MAJOR.0.0**.
* Second and third numbers (minor and patch) are generated by CI workflows, thus producing **major.minor.patch**.


# Workflows
Since GitHub-actions is the CI of choice - all of the following statements to be interpreted in this context. Vendor-specific statements applied.
* Each microservice and chart gets its own workflow under `.github/workflows` leveraging on->push->paths. Thus filtering a need for engaging.
* Workflow can be triggered by following events: push, workflow_dispatch, workflow_call, pull_request.
* Workflow is parameterized and by default only runs unit tests and/or lint.
* If parameter "inputs->release" is set to true - then after tests/lint we do build, assign version, then push, then sign.
* Version assignment is to be wrapped into job with `concurrency -> group: versioning_<artifact_type>_<artifact_name>` thus providing one version assignment at a time.
* Individual workflow can be used for:
  - automatic tests (push event)
  - automatic tests + enforcing version push (manually by developer)
  - embedding into other workflows which implement batch releases, driven by human decision.
* Previous item implies that to get something that can be deployed from "push" event - workflow must be triggered manually with "release" parameter set. This means that testing will be done twice (once on push and then on manual run). This is acceptable for now and to be reviewed later.
* Workflow must implement (or reuse) determining branch name, so that even if we build on refs/pull/456/merge - we still know source branch name to determine version assignment strategy (important for release/xx branches, see below).


# Version assignment
## Main and feature branches
Any branch — `master` or a feature branch — that runs a `release=true` build against `textbook-project/` or `textbook-charts/` draws from the same shared per-major minor counter (the `versions/services/<name>:<major>` image). This is deliberate: minor numbers are a global, monotonically increasing sequence per major version, not a per-branch concept. A feature-branch release consumes a real, permanent minor number even if that branch is never merged.

* Read version prefix file (e.g. `services/workhorse/version.txt`) and get major version from there (e.g. `2`)
* Look if image `versions/services/workhorse:2` exists (via curl).
  - If no - assume next minor to be 0.
  - If yes - do:

        docker pull versions/services/workhorse:2
        docker run --rm versions/services/workhorse:2
    and the output shows previous minor `{"minor": 54}`, which we increment by 1 (getting 55).
* Store this value in "self-extracting" form:

        echo -e 'FROM busybox:1.2.3\nCMD ["/bin/echo", "{\"minor\": 55}"]' |
          docker build --rm -t versions/services/workhorse:2 -f - .
        docker push versions/services/workhorse:2
        docker rmi versions/services/workhorse:2

  NOTE: docker commands are conceptual and show the essence of the operation. The usage of `crane` with its append/flatten/mutate features is still under consideration.

* New version composed as "content of version.txt" + "." + "content produced by running versions image if exists" +  zero "0" (e.g. 2.55.0)
* At this point version assumed assigned and we are ready to build `services/workhorse:2.55.0`.

## Release branches
* Read name of the branch (e.g. `release/service/workhorse/2.55.0/txt-field-processing`) and get version prefix from there (like `echo $branch|cut -f4 -d/` produces `2.55.0`).
* Trim patch component thus receiving `2.55`.
* Look if image `versions/services/workhorse:2.55` exists (via curl).
  - If yes - do:

        docker pull versions/services/workhorse:2.55
        docker run --rm versions/services/workhorse:2.55
    and the output shows previous patch `{"patch": 3}`, which we increment by 1 (getting 4).
  - If no - assume next patch to be 1 (for this example - lets assume this is exactly what happened).
* Store this value in "self-extracting" form:

        echo -e 'FROM busybox:1.2.3\nCMD ["/bin/echo", "{\"patch\": 1}"]' |
          docker build --rm -t versions/services/workhorse:2.55 -f - .
        docker push versions/services/workhorse:2.55
        docker rmi versions/services/workhorse:2.55
  
* New version composed as "major.minor extracted from field 4 of branch name"  + "." + "content produced by running versions image if exists" (e.g. 2.55.1)
* At this point version assumed assigned and we are ready to build `services/workhorse:2.55.1`.


# Promotion
Three infrastructures (environments) defined to start with: dev, qa, production

## DEV
Infrastructure driven by helm deployments via CLI, accepts all images (including manually build without signatures) and arbitrary values. This is a developers sandbox, place for experiments, smoke tests, peer reviews.

Developers can ignore versioning here, images from 'dev/' repository are acceptable.

Casual iteration uses a manual local workflow only: the developer runs `docker build` and `docker push` directly against the `dev/` repository from their own machine, choosing any free-form tag. No CI workflow is involved in this path — the CI `Workflows` section (test/lint, and the `release`-gated build/version/push/sign path) does not cover `dev/` at all.

## QA
This is "test / staging" area. Here and beyound we only accept signed images with provenance attestation (as specified above) and deployments via git/argocd appsets (which induces signed OCI packaged charts). All "builds" and "deployments" are completely traceable and reproducible.

Checking for CI signature here enforces ONLY artifacts versioned in a way described above, while GitOps approach enforces promotion history records.

## PRODUCTION
All same properties as QA, but exposed to end-users.

# Extras
## Services
* Not all directories under services/ are buildable services, if we need to treat directory as buildable service - we implement workflow.
## Shared libraries
* Shared application libraries are not produced separately and not versioned. Situation when multiple services in a monorepo rely on multiple/historical versions of the shared library developed in same repository is generally discouraged and explicitly forbidden for planning and implementing. This statement can be reviewed later.
## Helm charts
* Not all directories under deployment/charts/ are to be published. DevOps staff decides which of them have to be built/pushed based on which appsets ought to be configured. If not specified otherwise - "if chart has co-named buildable service - this chart must have workflow and has to be pushed.
* If helm charts require other charts (libraries or applications) - maintaining version integrity in scope of single git revision is the responsibility of developer.
* Updating version in Chart.yaml and pulling all the dependencies before pushing into OCI registry - is the responsibility of CI. This implies that we will have OCI artifact with attestation pointing to git revision, which contains Chart.yaml with different version. This is accepted.
* `appVersion` field for charts is out of scope and not used. Connection for chart version with application versions to be handled by argocd appsets and application.json files.

## CI
* Managing cosign keys is out of scope of this document