# Deploying the MAID app as a systemd service

Local port: **8017** (bound to 127.0.0.1, e.g. behind an nginx reverse proxy
for maid.dict.ws). To expose it on all interfaces instead, change
`--host 127.0.0.1` to `--host 0.0.0.0` in `maid.service`.

The unit assumes the app lives in **/data/maid** (a persistent location).
Do not run the service from /tmp/maid: /tmp is wiped on reboot and
`PrivateTmp=true` would hide it from the service anyway.

## 1. Copy the app to /data/maid

Only these paths are needed at runtime (uncut/ is optional, it is the raw
recordings served under /uncut/):

    sudo mkdir -p /data/maid
    sudo cp -a serve.py index.html data img vendor audio /data/maid/
    # optional: sudo cp -a uncut /data/maid/
    sudo chown -R chris:chris /data/maid

## 2. Install and start the unit

    sudo cp deploy/maid.service /etc/systemd/system/maid.service
    sudo systemctl daemon-reload
    sudo systemctl enable --now maid.service

## 3. Verify

    systemctl status maid.service
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8017/
    curl -s -o /dev/null -w '%{http_code}\n' 'http://127.0.0.1:8017/entry/?id=21064'
    journalctl -u maid.service -f

## Notes

- Runs as user `chris`; change User=/Group= if you create a dedicated
  service account (then chown /data/maid accordingly).
- Logs go to the journal (`journalctl -u maid.service`).
- Restart after updating data/audio: `sudo systemctl restart maid.service`
  (entries are loaded once at startup).
