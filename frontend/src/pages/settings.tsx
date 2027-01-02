import { parseApiTimestamp } from "@/lib/api/timestamps";
import { useFeedback } from "@/components/ui/useFeedback";
/**
 * User settings page — profile, API keys, invite codes
 */

import { AuthGate } from "@/components/AuthGate";
import { ThemeSelect } from "@/components/ThemeSelect";
import { useAuth } from "@/contexts/AuthContext";
import { useRole } from "@/contexts/RoleContext";
import { apiKeysApi, inviteCodesApi, profileApi } from "@/lib/api/settings";
import type { APIKeyInfo, APIKeyResponse, InviteCode } from "@/lib/api/settings";
import { useSidebarChoice } from "@/lib/hooks/useSidebarChoice";
import { formatDistanceToNow } from "date-fns";
import { useCallback, useEffect, useState } from "react";

export default function SettingsPage() {
  return (
    <AuthGate>
      <div className="min-h-screen bg-background">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
          <h1 className="text-2xl font-bold text-foreground">Settings</h1>
          <ProfileSection />
          <AppearanceSection />
          <NotificationsSection />
          <APIKeysSection />
          <InviteCodesSection />
        </div>
      </div>
    </AuthGate>
  );
}

// ---------------------------------------------------------------------------
// Profile section
// ---------------------------------------------------------------------------

function ProfileSection() {
  const { user } = useAuth();
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    setDisplayName(user?.display_name ?? "");
  }, [user?.display_name]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setMessage(null);

    if (newPassword && newPassword !== confirmPassword) {
      setMessage({ type: "error", text: "New passwords do not match" });
      return;
    }

    const payload: Record<string, string> = {};
    if (displayName.trim() && displayName.trim() !== user?.display_name) {
      payload.display_name = displayName.trim();
    }
    if (newPassword) {
      payload.current_password = currentPassword;
      payload.new_password = newPassword;
    }

    if (Object.keys(payload).length === 0) {
      setMessage({ type: "error", text: "No changes to save" });
      return;
    }

    setIsSaving(true);
    try {
      await profileApi.update(payload);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setMessage({ type: "success", text: "Profile updated" });
    } catch (err) {
      setMessage({ type: "error", text: err instanceof Error ? err.message : "Failed to update profile" });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <section className="bg-surface rounded-lg border border-line p-6">
      <h2 className="text-lg font-semibold text-foreground mb-4">Profile</h2>
      <form onSubmit={handleSave} className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-secondary mb-1">
            Email
          </label>
          <p className="text-sm text-muted">{user?.email}</p>
        </div>
        <div>
          <label htmlFor="display-name" className="block text-sm font-medium text-secondary mb-1">
            Display name
          </label>
          <input id="display-name"
            type="text"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            className="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface text-foreground text-sm"
          />
        </div>

        <div className="pt-2 border-t border-line">
          <p className="text-sm font-medium text-secondary mb-3">Change password</p>
          <div className="space-y-3">
            <div>
              <label htmlFor="current-password" className="block text-xs text-secondary mb-1">Current password</label>
              <input id="current-password"
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                autoComplete="current-password"
                className="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface text-foreground text-sm"
              />
            </div>
            <div>
              <label htmlFor="new-password" className="block text-xs text-secondary mb-1">New password</label>
              <input id="new-password"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                autoComplete="new-password"
                className="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface text-foreground text-sm"
              />
            </div>
            <div>
              <label htmlFor="confirm-password" className="block text-xs text-secondary mb-1">Confirm new password</label>
              <input id="confirm-password"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
                className="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface text-foreground text-sm"
              />
            </div>
          </div>
        </div>

        {message && (
          <p className={`text-sm ${message.type === "success" ? "text-success" : "text-danger"}`}>
            {message.text}
          </p>
        )}

        <button
          type="submit"
          disabled={isSaving}
          className="px-4 py-2 bg-accent text-on-accent rounded-lg hover:bg-accent disabled:opacity-50 transition-colors text-sm font-medium"
        >
          {isSaving ? "Saving..." : "Save changes"}
        </button>
      </form>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Appearance section
// ---------------------------------------------------------------------------

function AppearanceSection() {
  const { showEvery, setShowEvery } = useSidebarChoice();
  return (
    <section id="appearance" className="scroll-mt-20 bg-surface rounded-lg border border-line p-6">
      <h2 className="text-lg font-semibold text-foreground mb-1">Appearance</h2>
      <p className="text-sm text-muted mb-4">Choose a color theme for this browser. System follows your device setting.</p>
      <div className="max-w-xs"><ThemeSelect /></div>
      <div className="mt-6 border-t border-line pt-5">
        <label className="flex items-center gap-3 text-sm text-foreground">
          <input
            type="checkbox"
            checked={showEvery}
            onChange={(e) => setShowEvery(e.target.checked)}
            aria-describedby="sidebar-choice-help"
            className="h-4 w-4 rounded border-line-strong"
          />
          Show every destination in the sidebar
        </label>
        <p id="sidebar-choice-help" className="mt-2 text-sm text-muted">
          Adds Documents, Evidence, Collections, Relationships and Saved searches to the sidebar. Search finds them either way. Kept for your account in this browser.
        </p>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Notifications section
// ---------------------------------------------------------------------------

function NotificationsSection() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    let active = true;
    profileApi
      .get()
      .then((profile) => {
        if (!active) return;
        if (typeof profile.email_notifications_enabled === "boolean") setEnabled(profile.email_notifications_enabled);
        else setLoadFailed(true);
      })
      .catch(() => {
        if (active) setLoadFailed(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleToggle = async (next: boolean) => {
    setIsSaving(true);
    setMessage(null);
    try {
      // The checkbox shows what the server stored, not what was clicked.
      const profile = await profileApi.update({ email_notifications_enabled: next });
      setEnabled(profile.email_notifications_enabled);
      setMessage({ type: "success", text: profile.email_notifications_enabled ? "Mission emails are on" : "Mission emails are off" });
    } catch (err) {
      setMessage({ type: "error", text: err instanceof Error ? err.message : "Failed to update notifications" });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <section id="notifications" className="scroll-mt-20 bg-surface rounded-lg border border-line p-6">
      <h2 className="text-lg font-semibold text-foreground mb-1">Notifications</h2>
      <p className="text-sm text-muted mb-4">Email me when one of my missions completes, fails validation or is blocked.</p>
      {loadFailed ? (
        <p className="text-sm text-danger">Could not load your notification preference.</p>
      ) : enabled === null ? (
        <p role="status" className="text-sm text-muted">Loading notification preference…</p>
      ) : (
        <label className="flex items-center gap-3 text-sm text-foreground">
          <input
            type="checkbox"
            checked={enabled}
            disabled={isSaving}
            onChange={(e) => void handleToggle(e.target.checked)}
            className="h-4 w-4 rounded border-line-strong"
          />
          Mission emails
        </label>
      )}
      {message && (
        <p role="status" className={`mt-3 text-sm ${message.type === "success" ? "text-success" : "text-danger"}`}>
          {message.text}
        </p>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// API Keys section
// ---------------------------------------------------------------------------

function APIKeysSection() {
  const { askConfirmation, feedback } = useFeedback();
  const [keys, setKeys] = useState<APIKeyInfo[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [newKeyName, setNewKeyName] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [createdKey, setCreatedKey] = useState<APIKeyResponse | null>(null);
  const [copiedKeyId, setCopiedKeyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchKeys = useCallback(async () => {
    try {
      const data = await apiKeysApi.list();
      setKeys(data.keys);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load API keys");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchKeys();
  }, [fetchKeys]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setIsCreating(true);
    setError(null);
    setCreatedKey(null);
    try {
      const key = await apiKeysApi.create({ name: newKeyName.trim() });
      setCreatedKey(key);
      setNewKeyName("");
      await fetchKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create API key");
    } finally {
      setIsCreating(false);
    }
  };

  const handleDelete = async (keyId: string, name: string) => {
    if (!await askConfirmation(`Revoke API key "${name}"? Any integrations using it will stop working.`)) return;
    try {
      await apiKeysApi.delete(keyId);
      await fetchKeys();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke API key");
    }
  };

  const handleCopy = async (text: string, id: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKeyId(id);
      setTimeout(() => setCopiedKeyId(null), 2000);
    } catch {
      // ignore
    }
  };

  return (
    <section className="bg-surface rounded-lg border border-line p-6">
      {feedback}
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-foreground">API Keys</h2>
        <span className="text-xs text-muted">Used by MCP and external integrations</span>
      </div>

      {error && (
        <p className="mb-4 text-sm text-danger">{error}</p>
      )}

      {/* New key created — show full key once */}
      {createdKey && (
        <div className="mb-4 p-4 bg-success-surface border border-success-line rounded-lg">
          <p className="text-sm font-medium text-success mb-2">
            API key created — copy it now, it won&apos;t be shown again.
          </p>
          <div className="flex items-center gap-3">
            <code className="text-sm font-mono bg-success-surface px-3 py-1.5 rounded text-success break-all">
              {createdKey.key}
            </code>
            <button
              onClick={() => handleCopy(createdKey.key, "new")}
              className="shrink-0 px-3 py-1.5 text-xs bg-success-surface text-success rounded hover:bg-success-surface transition-colors"
            >
              {copiedKeyId === "new" ? "Copied!" : "Copy"}
            </button>
          </div>
        </div>
      )}

      {/* Create form */}
      <form onSubmit={handleCreate} className="flex gap-3 mb-6">
        <input
          type="text"
          value={newKeyName}
          onChange={(e) => setNewKeyName(e.target.value)}
          placeholder="Key name (e.g. MCP local)"
          className="min-w-0 flex-1 px-3 py-2 border border-line-strong rounded-lg bg-surface text-foreground text-sm"
        />
        <button
          type="submit"
          disabled={isCreating || !newKeyName.trim()}
          className="shrink-0 whitespace-nowrap px-4 py-2 bg-accent text-on-accent rounded-lg hover:bg-accent disabled:opacity-50 transition-colors text-sm font-medium"
        >
          {isCreating ? "Creating..." : "Create key"}
        </button>
      </form>

      {/* Key list */}
      {isLoading ? (
        <p className="text-sm text-muted">Loading...</p>
      ) : keys.length === 0 ? (
        <p className="text-sm text-muted">No API keys yet.</p>
      ) : (
        <ul className="space-y-2">
          {keys.map((key) => (
            <li
              key={key.id}
              className="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between py-3 px-4 bg-background rounded-lg"
            >
              <div className="min-w-0">
                <p className="break-words text-sm font-medium text-foreground">{key.name}</p>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-0.5">
                  <code className="text-xs text-muted font-mono">{key.key_prefix}…</code>
                  <span className="text-xs text-muted">
                    Created {formatDistanceToNow(parseApiTimestamp(key.created_at), { addSuffix: true })}
                  </span>
                  {key.last_used_at && (
                    <span className="min-w-0 text-xs text-muted">
                      Last used {formatDistanceToNow(parseApiTimestamp(key.last_used_at), { addSuffix: true })}
                      {key.last_client && (
                        <> by <code className="font-mono [overflow-wrap:anywhere]">{key.last_client}</code></>
                      )}
                    </span>
                  )}
                </div>
              </div>
              <button
                onClick={() => handleDelete(key.id, key.name)}
                className="shrink-0 whitespace-nowrap px-3 py-1 text-xs text-danger hover:bg-danger-surface rounded transition-colors"
              >
                Revoke
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Invite codes section
// ---------------------------------------------------------------------------

function InviteCodesSection() {
  const { isAdmin } = useRole();
  const [codes, setCodes] = useState<InviteCode[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [newCode, setNewCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchCodes = useCallback(async () => {
    try {
      const data = await inviteCodesApi.list();
      setCodes(data.codes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invite codes");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchCodes();
  }, [fetchCodes]);

  const handleGenerate = async () => {
    setIsCreating(true);
    setError(null);
    setNewCode(null);
    try {
      const data = await inviteCodesApi.create();
      setNewCode(data.code);
      setCopied(false);
      await fetchCodes();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate invite code");
    } finally {
      setIsCreating(false);
    }
  };

  const handleCopy = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore
    }
  };

  const handleDelete = async (codeId: string) => {
    try {
      await inviteCodesApi.delete(codeId);
      await fetchCodes();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete invite code");
    }
  };

  return (
    <section id="invites" className="scroll-mt-20 bg-surface rounded-lg border border-line p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="text-lg font-semibold text-foreground">Invite Codes</h2>
        {isAdmin && <button
          onClick={handleGenerate}
          disabled={isCreating}
          className="shrink-0 whitespace-nowrap px-3 py-1.5 text-sm bg-accent text-on-accent rounded-lg hover:bg-accent disabled:opacity-50 transition-colors font-medium"
        >
          {isCreating ? "Generating..." : "Generate code"}
        </button>}
      </div>

      {!isAdmin && <p className="mb-4 text-sm text-muted">Ask an admin for an invite code.</p>}

      {error && (
        <p className="mb-4 text-sm text-danger">{error}</p>
      )}

      {newCode && (
        <div className="mb-4 p-4 bg-success-surface border border-success-line rounded-lg">
          <p className="text-sm text-success mb-2">New invite code:</p>
          <div className="flex items-center gap-3">
            <code className="text-xl font-mono font-bold tracking-[0.25em] text-success">
              {newCode}
            </code>
            <button
              onClick={() => handleCopy(newCode)}
              className="px-3 py-1 text-sm bg-success-surface text-success rounded hover:bg-success-surface transition-colors"
            >
              {copied ? "Copied!" : "Copy"}
            </button>
          </div>
        </div>
      )}

      {isLoading ? (
        <p className="text-sm text-muted">Loading...</p>
      ) : codes.length === 0 ? (
        <p className="text-sm text-muted">No invite codes yet.</p>
      ) : (
        <ul className="space-y-2">
          {codes.map((code) => (
            <li
              key={code.id}
              className="flex flex-col items-start gap-3 sm:flex-row sm:items-center sm:justify-between py-2.5 px-4 bg-background rounded-lg"
            >
              <div className="flex flex-wrap items-center gap-4">
                <code className="font-mono text-base tracking-widest text-foreground">
                  {code.code}
                </code>
                <span
                  className={`shrink-0 whitespace-nowrap px-2 py-0.5 rounded-full text-xs font-medium ${
                    code.status === "unused"
                      ? "bg-success-surface text-success"
                      : code.status === "used"
                      ? "bg-surface text-secondary"
                      : "bg-warning-surface text-warning"
                  }`}
                >
                  {code.status}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs text-muted">
                  {parseApiTimestamp(code.created_at).toLocaleDateString()}
                </span>
                {code.status === "unused" && (
                  <>
                    <button
                      onClick={() => handleCopy(code.code)}
                      className="shrink-0 whitespace-nowrap text-xs text-accent-text underline underline-offset-4"
                    >
                      Copy
                    </button>
                    <button
                      onClick={() => handleDelete(code.id)}
                      className="shrink-0 whitespace-nowrap text-xs text-danger underline underline-offset-4"
                    >
                      Delete
                    </button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
