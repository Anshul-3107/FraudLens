# FraudLens Heartbeat on Vercel

Import the repository into Vercel and set Root Directory to heartbeat. Select Other for the framework, leave the build and install commands empty, and deploy. The public directory contains the site. The same-origin /api/health function checks one fixed Railway URL. No packages or secrets are required.

The page displays its own live checks. It checks immediately, then every four minutes while running. Browsers may pause hidden tabs. Returning to an overdue tab triggers a check. Successful responses can be shared for 30 seconds.

## Continuous monitoring

For Hobby, create one external HTTPS GET job at https://cron-job.org/ targeting https://fraudlens-production-b8753820.up.railway.app/api/health/ every four minutes. This works with the browser closed. The dashboard shows its own results, not the scheduler history.

For Pro, instead add this top-level property to vercel.json and redeploy to production.

    "crons": [{ "path": "/api/health", "schedule": "*/4 * * * *" }],

Use only one background scheduler. Extra checks from open pages can increase requests. Keeping Railway awake may increase charges. Scheduled checks can be delayed or missed.
