# Vedic Astrology App (Jyotish)

Rule-based Parashari astrology calculations + Claude-powered phala interpretation.
Runs on OCI Always Free tier — $0 compute cost.

## Architecture

```
React (Vite) → FastAPI → PyJHora + jyotishganit → Claude API
```

## OCI Infrastructure

| Resource | Name | OCID / Value |
|----------|------|------|
| VCN | ast-test | `ocid1.vcn.oc1.ap-hyderabad-1.amaaaaaakwetmsaal7rrqieojgurx3hvec2g3p55xktlim74gc7hoaarzuza` |
| Internet Gateway | ast-test-igw | `ocid1.internetgateway.oc1.ap-hyderabad-1.aaaaaaaadgajvl7gpz22yrpxziaxuw2mfi3w44tnyhr5mygrkhgc7i5ars7q` |
| Security List | ast-test-sl | Ingress: TCP 22/80/443/8000; Egress: all |
| Subnet | ast-test-public-subnet | 10.1.0.0/24 |
| VM | ast-test-vm | `140.245.195.68` — A1.Flex 2 OCPU 12 GB, Oracle Linux 8 |

## Quick Start

### 1. Bootstrap the VM (first time only)

```bash
ssh -i ~/.oci/vibe.key opc@140.245.195.68 'bash -s' < scripts/setup_vm.sh
```

Then set your Anthropic API key:
```bash
ssh -i ~/.oci/vibe.key opc@140.245.195.68
sudo vi /etc/systemd/system/astro.service
# Replace REPLACE_WITH_YOUR_KEY with your actual key
sudo systemctl daemon-reload && sudo systemctl restart astro
```

### 2. Deploy updates

```bash
./scripts/deploy.sh 140.245.195.68
```

### 3. Local development

**Backend:**
```bash
cd backend
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
uvicorn api:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev   # proxies /api → localhost:8000
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/chart` | Calculate Vedic birth chart |
| POST | `/interpret` | Generate phala via Claude |
| POST | `/interpret/stream` | Streaming phala (SSE) |
| POST | `/chart-and-interpret` | Both in one call |
| GET | `/health` | Liveness check |

### Example: Calculate chart

```bash
curl -X POST http://140.245.195.68:8000/chart \
  -H 'Content-Type: application/json' \
  -d '{"birth_dt":"1990-06-15T10:30:00","lat":28.6139,"lon":77.2090,"timezone":"Asia/Kolkata"}'
```

## File Structure

```
backend/
  chart_engine.py      # PyJHora + jyotishganit calculations
  interpretation.py    # Claude API phala generation
  api.py               # FastAPI routes
  requirements.txt

frontend/
  src/
    App.jsx            # Birth form + results
    ChartView.jsx      # D3.js North Indian chart
    main.jsx
  index.html
  vite.config.js
  package.json

scripts/
  setup_vm.sh          # VM bootstrap (run once)
  deploy.sh            # Deploy updates
```

## Verification Checklist

- [ ] Input a known chart from a Jyotish textbook
- [ ] Compare PyJHora yogas against book-stated yogas
- [ ] Compare planet degrees against Jagannatha Hora / astro.com
- [ ] Verify dasha periods match Vimshottari standard
- [ ] Claude interpretation references only detected yogas (no hallucinations)
