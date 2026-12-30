#!/usr/bin/env bash
#
# Call one job of the service (spec 5.5). Run by the scheduled workflows,
# sync.yml, publish.yml, adapt.yml and garmin.yml:
#
#   SERVICE_URL=https://... JOB_SECRET=... bash .github/scripts/call-job.sh sync
#   SERVICE_URL=https://... JOB_SECRET=... bash .github/scripts/call-job.sh publish
#   SERVICE_URL=https://... JOB_SECRET=... bash .github/scripts/call-job.sh adapt
#   SERVICE_URL=https://... JOB_SECRET=... bash .github/scripts/call-job.sh garmin
#
# The log of a workflow in a public repository is public. So this script:
#
# - prints one line, at the end, and nothing while it works: the times of its
#   lines are public too;
# - never prints the address, the secret, or anything the service or curl
#   says. An error of curl's names the host, and GitHub hides a secret only
#   where its whole value appears;
# - takes the same time whatever the job did (RUN_SECONDS), to within a second
#   (bash's SECONDS counts whole seconds crossed). A sync that brings
#   in a new activity takes longer than one that finds nothing, and a run's
#   length would say in which hours the athlete trained.
#
# It exits 0 when the job ran and 1 otherwise, with a sentence that says which
# side to look at. The sentences are the same for every job but a 409's, which
# gives the job's own reason. tests/scripts/test_call_job.py in the backend runs
# it against a stand-in service and against the application.

set -u

job=${1:-}
case "$#:$job" in
  1:*[!a-z]* | 1: | [!1]:*)
    echo "Usage: call-job.sh <job>, the job's name in small letters"
    exit 2
    ;;
esac

# How long to wait for a sleeping service, how often to ask it, how long a
# run takes in all, and how long the job itself may take. In seconds.
wake_seconds=${WAKE_SECONDS:-300}
poll_seconds=${POLL_SECONDS:-5}
run_seconds=${RUN_SECONDS:-240}
job_seconds=${JOB_SECONDS:-180}

# Say one thing and stop. `SECONDS` is how long this script has run.
say() {
  echo "$1"
  exit "$2"
}

# The same, once the run is as long as every other run.
finish() {
  local left=$((run_seconds - SECONDS))
  if [ "$left" -gt 0 ]; then
    sleep "$left"
  fi
  say "$1" "$2"
}

# Nothing is asked of the service without these, so the length of such a run
# says nothing about it: no need to make it longer.
[ -n "${SERVICE_URL:-}" ] ||
  say "SERVICE_URL is not set. Add it to this repository's Actions secrets." 1
[ -n "${JOB_SECRET:-}" ] ||
  say "JOB_SECRET is not set. Add it to this repository's Actions secrets." 1

base=${SERVICE_URL%/}

# The free host puts the service to sleep, and waking takes about a minute
# (spec 5.4). Only the application answers /health like this; whatever the host
# says meanwhile, an error or a page of its own, is not it.
awake() {
  [ "$(curl -s -m 20 "$base/health" 2>/dev/null)" = '{"status":"ok"}' ]
}

until awake; do
  [ "$SECONDS" -lt "$wake_seconds" ] ||
    finish "The service did not wake up within $wake_seconds seconds." 1
  sleep "$poll_seconds"
done

# The job answers with a status and no body. Whatever body there is, is dropped.
status=$(
  curl -s -o /dev/null -w '%{http_code}' -m "$job_seconds" -X POST \
    -H "Authorization: Bearer $JOB_SECRET" "$base/api/internal/jobs/$job" 2>/dev/null
)

# A 409 is the one answer whose reason is the job's own (spec 5.5). A job not
# named here is given a sentence that names no reason: the adapt and garmin jobs
# among them, which never answer 409.
case "$job" in
  sync) cannot="The service cannot sync as things stand (409). Its Settings screen says why." ;;
  publish) cannot="The service cannot publish as things stand (409). Publishing is turned off there, or no API key is set: Planning and Settings say which." ;;
  *) cannot="The service cannot run the $job job as things stand (409)." ;;
esac

case "$status" in
  204) finish "The $job job ran." 0 ;;
  401) finish "The service refused the job secret (401). JOB_SECRET in this repository's Actions secrets is not the one set on the service." 1 ;;
  403) finish "No job secret is set on the service (403). Set JOB_SECRET in the service's environment." 1 ;;
  409) finish "$cannot" 1 ;;
  502) finish "Intervals.icu refused the key or could not be reached (502)." 1 ;;
  503) finish "Intervals.icu limits the calls (503). The next run tries again." 1 ;;
  404) finish "The service has no such job (404). Check SERVICE_URL, and that the service is up to date." 1 ;;
  [1-5][0-9][0-9]) finish "The service answered $status." 1 ;;
  *) finish "The service gave no answer to the job." 1 ;;
esac
