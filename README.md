# FraudShield
 
[Live dashboard](https://fraudshield-risk.vercel.app/)

FraudShield uses XGBoost and Isolation Forest to prioritize synthetic transactions for review. Explore risk factors, investigate cases and export reports.

## Deployment
Deploy render.yaml from the repository root on Render. Set FRONTEND_ORIGIN on the Render service to the exact Vercel production origin including https://. Deploy frontend/ on Vercel with RENDER_URL set to the Render HTTPS origin. Rebuild after changing RENDER_URL. Verify /dashboard/, transaction updates and exports.

This is a shared synthetic sandbox. All visitors can view and edit the same demo records. Never enter personal data or secrets. SQLite resets on Render free service restarts. The first request after idle may need a retry while the service wakes.
