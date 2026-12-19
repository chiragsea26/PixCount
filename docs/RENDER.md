# Pix Count on Render

Use one native Python Web Service with one instance for a private demonstration.
Pix Count keeps pairing, login sessions and the live camera queue in that process.
Restarting the service requires signing in and pairing again.

## Deployment

1. Check the repository and branch in the Render service settings. Push the updated files to that repository, preserving the folder names. Include `models/coco.names`, `models/yolov4-tiny.cfg` and the actual `models/yolov4-tiny.weights` file. Keep customer data, backups, passwords and logs out of Git.
2. In **Environment**, add `PIXCOUNT_PASSWORD`. Generate a unique random password of 16 to 256 characters in a password manager. Save the password there. The service refuses to start without it.
3. Use Python 3.12 or later. Leave Root Directory empty when `launch.py` and `requirements.txt` are at the repository root. Set these values in **Settings**.

| Field | Value |
| --- | --- |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python -u launch.py --cloud` |
| Health Check Path | `/healthz` |
| Instances | 1 |

4. Deploy the latest commit. Render supplies `PORT` and `RENDER_EXTERNAL_URL` and handles HTTPS. The Windows launcher and certificate helper are not used.
5. Open the public HTTPS URL, sign in and select **Try a sample photo**. Check for three washers. Choose **Add camera** for a camera-only phone, scan the private QR and approve the four-digit code. Use **Disconnect camera** when done. **Full phone app** gives wider access including saved sessions. Revoke its links with **Disconnect phones**.

## Limits

- Video frames travel to Render for processing. Use test footage until you have approved cloud processing and checked the counting speed with real batches.
- Free Render storage is temporary. Export backups after testing. SQLite files and local backups can disappear on idle spin-down, restart or redeploy. For durable SQLite storage on a paid service, mount a persistent disk and set `COUNTER_DB` to a file on it, for example `/var/data/counter.sqlite3`.
- This setup has a shared dashboard password and a single camera queue. It does not isolate multiple customers. Browser sessions expire after 12 hours. Scheduled reports use server time.
- The included model is YOLOv4-tiny. The optional YOLO-World packages and weights are separate and are not installed by this build.

## Checks

From the project root, run `python -B launch.py --cloud --check` for the file and model checks and `python -B -m tests.test_cloud` for isolated HTTP checks. Run `python -B -m tests.verify` for the local service checks on Windows.
