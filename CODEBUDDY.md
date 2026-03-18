# CODEBUDDY.md This file provides guidance to CodeBuddy when working with code in this repository.

## Project Overview

TKE Skill is a lightweight Tencent Cloud TKE (Tencent Kubernetes Engine) operations tool designed as a Skill for AI Coding Agents. It enables cluster management through a Python CLI (`tke_cli.py`) without requiring an MCP Server.

**Target Users**: AI Coding Agents (OpenClaw, CodeBuddy, Claude Code, Gemini CLI) and direct CLI users.

## Common Commands

### Install Dependencies
```bash
pip install tencentcloud-sdk-python-tke
```

### Run CLI Commands
```bash
# List clusters
python tke_cli.py clusters --region ap-guangzhou

# Query cluster status
python tke_cli.py cluster-status --cluster-ids cls-xxx

# Get kubeconfig
python tke_cli.py kubeconfig --cluster-id cls-xxx

# Query node pools
python tke_cli.py node-pools --cluster-id cls-xxx
```

### Credential Configuration
Set environment variables before running:
```bash
export TENCENTCLOUD_SECRET_ID=YourSecretId
export TENCENTCLOUD_SECRET_KEY=YourSecretKey
```

Or pass credentials via CLI arguments: `--secret-id` / `--secret-key`

## Architecture

### Core Components

**`tke_cli.py`** - Single-file Python CLI implementing all TKE operations:
- Uses `argparse` for command parsing with subcommands
- Credentials: CLI args > environment variables (fallback)
- API calls via `tencentcloud-sdk-python-tke` CommonClient
- All output is JSON formatted

**`SKILL.md`** - Agent instruction file (system prompt):
- Defines how AI agents should use `tke_cli.py`
- Contains command templates with `{baseDirectory}` placeholder
- Includes standard operation workflows (cluster inspection, kubeconfig retrieval, endpoint management)
- Specifies output format requirements

### Command Structure

| Command | Type | Description |
|---------|------|-------------|
| `clusters` | Read | List clusters with optional filtering |
| `cluster-status` | Read | Query cluster health status |
| `cluster-level` | Read | Query cluster specifications |
| `endpoints` | Read | Query cluster access endpoints |
| `endpoint-status` | Read | Query endpoint creation status |
| `kubeconfig` | Read | Retrieve cluster kubeconfig |
| `node-pools` | Read | List node pools (uses API v2022-05-01) |
| `create-endpoint` | **Write** | Enable cluster access (intranet/extranet) |
| `delete-endpoint` | **Write** | Disable cluster access |

### API Versioning

Most commands use TKE API version `2018-05-25`. The `node-pools` command uses version `2022-05-01` for newer node pool features.

### Integration Pattern

When used as a Skill:
1. Agent loads `SKILL.md` as system prompt
2. Agent executes `tke_cli.py` commands via Bash
3. JSON output is parsed and presented to users in table format
4. For in-cluster K8s operations, recommend pairing with Kubernetes Specialist Skill
