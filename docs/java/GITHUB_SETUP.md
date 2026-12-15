# GitHub Repository Setup Guide

This guide sets up the GitHub App that the workflows use, and describes how JitPack builds the SDK.

## Overview

The Java SDK is published only on JitPack:

| Channel | Purpose | Trigger |
|---------|---------|---------|
| **JitPack** | Builds on demand from GitHub | Automatic on-demand (at release time, `verify-jitpack` makes the first request for the version) |

There is no Maven Central publication, so no Central Portal token and no GPG signing key are needed.

## Required GitHub Secrets

Navigate to: **Repository → Settings → Secrets and variables → Actions → Secrets**

| Secret | Description | How to Obtain |
|--------|-------------|---------------|
| `CI_APP_PRIVATE_KEY` | GitHub App private key (PEM format) | See [GitHub App Setup](#github-app-setup) below |

## Required GitHub Variables

Navigate to: **Repository → Settings → Secrets and variables → Actions → Variables**

| Variable | Description | Example |
|----------|-------------|---------|
| `CI_APP_CLIENT_ID` | Client ID of the GitHub App | `Iv23li…` |

Every secret and variable the workflows use, and which job uses it: [`../RELEASE_AND_PUBLISH.md`](../RELEASE_AND_PUBLISH.md#secrets-variables-and-environments).

## GitHub App Setup

The release workflow uses a GitHub App to bypass branch protection rules and trigger downstream workflows. `publish.yaml`, `generate-clients.yaml` and `cli_sync.yaml` use a token of the same App. `cli_sync.yaml` opens pull requests in the product repositories named in `cli_sync.yaml` and in `.github/workflows/cli-sync-config/`, so the App must be installed on those repositories too.

### Why a GitHub App?

- `GITHUB_TOKEN` cannot trigger other workflows (e.g., tag push → publish workflow)
- Personal Access Tokens are tied to individual accounts
- GitHub Apps provide organization-level automation

### Create the GitHub App

1. Go to **Organization Settings → Developer settings → GitHub Apps → New GitHub App**
   (Or for personal repos: **Settings → Developer settings → GitHub Apps**)

2. Configure the app:
   - **Name**: `T-0 SDK Release Bot` (or similar)
   - **Homepage URL**: Your repository URL
   - **Webhook**: Uncheck "Active" (not needed)

3. Set permissions:
   - **Repository permissions**:
     - Contents: Read & Write
     - Metadata: Read-only
     - Pull requests: Read & Write (`cli_sync.yaml` opens them)
   - **No organization permissions needed**

4. Create the app and note the **Client ID** (shown on the app's settings page)

5. Generate a private key:
   - Scroll to "Private keys" section
   - Click "Generate a private key"
   - Save the downloaded `.pem` file securely

6. Install the app:
   - Go to the app's settings → Install App
   - Install on your organization/account
   - Select this repository and every product repository that `cli_sync.yaml` opens pull requests in

### Add to GitHub Secrets/Variables

1. **Secret**: `CI_APP_PRIVATE_KEY`
   - Copy the entire contents of the `.pem` file
   - Include `-----BEGIN RSA PRIVATE KEY-----` and `-----END RSA PRIVATE KEY-----`

2. **Variable**: `CI_APP_CLIENT_ID`
   - The Client ID from the app's settings page

## JitPack Setup

JitPack requires **no GitHub secrets or configuration**. It works automatically:

1. JitPack reads `jitpack.yml` from the repository root
2. When a user requests a dependency, JitPack:
   - Clones the repository
   - Runs the build commands from `jitpack.yml`
   - Caches and serves the artifacts

### JitPack Configuration

The root [`jitpack.yml`](../../jitpack.yml) sets the JDK and runs `./gradlew :sdk:publishToMavenLocal` in `java/`.

> **Note:** Only the SDK is published via JitPack. The CLI is distributed as a GitHub Release asset.

### Verify JitPack

1. Push a tag or commit to GitHub
2. Visit https://jitpack.io/#t-0-network/provider-sdk
3. Click "Get it" on your version to trigger a build
4. Check the build log for any issues

### JitPack Artifact Coordinates

| Module | JitPack Coordinates |
|--------|---------------------|
| SDK | `com.github.t-0-network:provider-sdk:TAG` |

Where `TAG` can be:
- Release version: `1.0.33` (the bare version; the git tag is `v1.0.33`)
- Branch: `master-SNAPSHOT`
- Commit hash: `abc1234`

## Setup Checklist

### One-Time Setup

- [ ] Create GitHub App for releases
- [ ] Install GitHub App on this repository and on the product repositories that `cli_sync.yaml` opens pull requests in

### GitHub Configuration

- [ ] Add secret: `CI_APP_PRIVATE_KEY`
- [ ] Add variable: `CI_APP_CLIENT_ID`

### Verification

- [ ] Verify JitPack can build: https://jitpack.io/#t-0-network/provider-sdk

## Workflow Reference

| Workflow | File | Trigger | Purpose |
|----------|------|---------|---------|
| CI | `.github/workflows/ci-{go,node,python,java,csharp,cli}.yaml` | Push to master, PRs (path-filtered) | Build and test per ecosystem |
| Release | `.github/workflows/release.yaml` | Manual dispatch | Create release, tag, update versions |
| Publish | `.github/workflows/publish.yaml` | Tag push | Publish every SDK (npm, PyPI, NuGet, the Go module tag) and upload the CLI to the GitHub Release; see [`../RELEASE_AND_PUBLISH.md`](../RELEASE_AND_PUBLISH.md) |

### Release Process Flow

```
1. Manual: Run "Release" workflow
   ↓
2. Automatic: Updates version, creates tag, commits
   ↓
3. Automatic: Tag triggers "Publish" workflow
   ↓
4. Automatic: `verify-jitpack` in the Publish workflow requests the version, and JitPack builds on that first request
```

## Troubleshooting

### Release Workflow Can't Push

```
refusing to allow a GitHub App to create or update workflow
```

- Ensure GitHub App has "Contents: Read & Write" permission
- Verify the app is installed on the repository

### JitPack Build Fails

Check the build log at: `https://jitpack.io/#t-0-network/provider-sdk/TAG`

Common issues:
- JDK version mismatch
