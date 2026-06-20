"use client";

import { Link2, LogIn, Unlink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

const API_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_PIVOT_API_URL ??
  process.env.NEXT_PUBLIC_PIVOT_BACKEND_URL ??
  "http://127.0.0.1:8080";
const TENANT_ID = "00000000-0000-0000-0000-000000000101";
const USER_ID = "00000000-0000-0000-0000-000000009001";

type ApiEnvelope<T> = {
  data: T;
};

type ApiErrorEnvelope = {
  error?: {
    code: string;
    message: string;
  };
};

type GitHubLogin = {
  authorization_url: string;
  dev_callback_url: string;
  requested_scopes: string[];
  repo_access_granted: boolean;
  expires_at: string;
};

type ExternalAccount = {
  id: string;
  external_subject: string;
  metadata: {
    login?: string;
    email?: string;
    repo_access_granted?: boolean;
  };
};

type GitHubCallback = {
  external_account: ExternalAccount;
  github_login: string;
  email: string;
  repo_access_granted: boolean;
};

type GitHubUnlink = {
  removed: boolean;
  external_account_id: string | null;
};

export default function LoginPage() {
  const [login, setLogin] = useState<GitHubLogin | null>(null);
  const [account, setAccount] = useState<ExternalAccount | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function startGitHubLogin() {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const nextLogin = await apiRequest<GitHubLogin>("/api/auth/github/login");
      setLogin(nextLogin);
      setNotice("GitHub login started");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function completeDevCallback() {
    if (!login) {
      return;
    }
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const callbackUrl = new URL(login.dev_callback_url);
      const completed = await apiRequest<GitHubCallback>(
        `${callbackUrl.pathname}${callbackUrl.search}`
      );
      setAccount(completed.external_account);
      setNotice(`GitHub linked as ${completed.github_login}`);
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function unlinkGitHub() {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await apiRequest<GitHubUnlink>("/api/auth/github/account", {
        method: "DELETE"
      });
      setAccount(null);
      setNotice(result.removed ? "GitHub account unlinked" : "No GitHub account linked");
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-screen">
      <section className="login-panel" aria-label="Admin login">
        <div className="brand-block login-brand">
          <div className="brand-mark">N</div>
          <div>
            <div className="brand-title">Pivot</div>
            <div className="brand-subtitle">Control Plane</div>
          </div>
        </div>

        <form className="login-form">
          <label>
            <span>Email</span>
            <input type="email" defaultValue="admin@pivot.local" />
          </label>
          <label>
            <span>Password</span>
            <input type="password" defaultValue="pivot-demo" />
          </label>
          <Link className="primary-action" href="/">
            Sign in
          </Link>
        </form>

        <div className="github-login-panel">
          <button className="secondary-action" disabled={busy} onClick={() => void startGitHubLogin()} type="button">
            <LogIn size={16} aria-hidden="true" />
            GitHub
          </button>
          {login ? (
            <div className="github-login-links">
              <a className="secondary-action" href={login.authorization_url}>
                <Link2 size={16} aria-hidden="true" />
                Open GitHub
              </a>
              <button className="secondary-action" disabled={busy} onClick={() => void completeDevCallback()} type="button">
                <LogIn size={16} aria-hidden="true" />
                Dev callback
              </button>
            </div>
          ) : null}
          {account ? (
            <div className="github-account-box">
              <strong>{account.metadata.login ?? account.external_subject}</strong>
              <span>{account.metadata.email ?? "GitHub account"}</span>
              <span>{account.metadata.repo_access_granted ? "repo access" : "login only"}</span>
              <button className="icon-text-button danger" disabled={busy} onClick={() => void unlinkGitHub()} type="button">
                <Unlink size={16} aria-hidden="true" />
              </button>
            </div>
          ) : null}
          {notice ? <div className="notice">{notice}</div> : null}
          {error ? <div className="notice error">{error}</div> : null}
        </div>
      </section>
    </main>
  );
}

async function apiRequest<T>(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set("x-pivot-tenant-id", TENANT_ID);
  headers.set("x-pivot-user-id", USER_ID);
  headers.set("x-pivot-role-codes", "customer_admin");
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("content-type", "application/json");
  }

  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers
  });
  const payload = (await response.json().catch(() => ({}))) as ApiEnvelope<T> & ApiErrorEnvelope;
  if (!response.ok) {
    throw new Error(payload.error?.message ?? response.statusText);
  }
  return payload.data;
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Request failed";
}
