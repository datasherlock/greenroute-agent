# Load Testing GreenRoute

Run locally against `make run` (port 8080):

```bash
uvx locust==2.31.1 \
  -f tests/load_test/load_test.py \
  --headless \
  -H http://127.0.0.1:8080 \
  -t 30s -u 5 -r 1
```

In GitHub Actions staging deployments, `.github/workflows/deploy.yml` executes this test automatically with an OIDC identity token (`_ID_TOKEN`) before promoting the container image to production.
