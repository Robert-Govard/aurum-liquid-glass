import { useState } from "react";
import { Copy, KeyRound, Smartphone } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Select } from "@/components/ui/Select";
import { useAccounts } from "@/hooks/useAccounts";
import {
  useIssueQuickEntryToken,
  useQuickEntryStatus,
  useRevokeQuickEntryToken,
  useUpdateQuickEntrySettings,
} from "@/hooks/useQuickEntry";
import { useTranslation } from "@/lib/i18n";
import { getApiBase } from "@/lib/serverUrl";

/** Quick entry: a personal key for the «Aurum: трата» iPhone shortcut
 * (Back Tap → name → amount → recorded). The key is shown once, right after
 * it is issued — the server only keeps its hash. */
export function QuickEntryCard() {
  const { t } = useTranslation();
  const { data: status } = useQuickEntryStatus();
  const { data: accounts } = useAccounts();
  const issue = useIssueQuickEntryToken();
  const revoke = useRevokeQuickEntryToken();
  const updateSettings = useUpdateQuickEntrySettings();
  const [token, setToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // The web build talks to its own origin (getApiBase() is a relative
  // "/api"); the native build to whatever server the user configured.
  const apiBase = getApiBase();
  const server = apiBase.startsWith("http") ? apiBase.replace(/\/api\/?$/, "") : window.location.origin;

  function handleIssue() {
    if (status?.has_token && !window.confirm(t("quick.reissueConfirm"))) return;
    setCopied(false);
    issue.mutate(undefined, { onSuccess: (data) => setToken(data.token) });
  }

  function handleRevoke() {
    if (!window.confirm(t("quick.revokeConfirm"))) return;
    setToken(null);
    revoke.mutate();
  }

  async function handleCopy() {
    if (!token) return;
    try {
      await navigator.clipboard.writeText(token);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Smartphone size={18} />
          {t("quick.title")}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-text-secondary">{t("quick.description")}</p>

        {token ? (
          <div className="space-y-2 rounded-xl bg-surface-2 p-3">
            <p className="text-xs text-text-muted">{t("quick.tokenOnce")}</p>
            <code className="block break-all font-mono text-sm text-text-primary">{token}</code>
            <Button variant="secondary" onClick={handleCopy} className="w-full sm:w-auto">
              <Copy size={16} />
              {copied ? t("quick.copied") : t("quick.copy")}
            </Button>
          </div>
        ) : (
          <p className="text-sm text-text-primary">
            {status?.has_token ? t("quick.statusOn") : t("quick.statusOff")}
          </p>
        )}

        <div className="flex flex-col gap-2 sm:flex-row">
          <Button onClick={handleIssue} disabled={issue.isPending} className="sm:w-auto">
            <KeyRound size={16} />
            {status?.has_token ? t("quick.reissue") : t("quick.issue")}
          </Button>
          {status?.has_token && (
            <Button variant="ghost" onClick={handleRevoke} disabled={revoke.isPending} className="sm:w-auto">
              {t("quick.revoke")}
            </Button>
          )}
        </div>

        <div className="space-y-1">
          <label className="text-sm text-text-secondary" htmlFor="quick-account">
            {t("quick.account")}
          </label>
          <Select
            id="quick-account"
            value={status?.quick_account_id ?? ""}
            disabled={!status || updateSettings.isPending}
            onChange={(event) => updateSettings.mutate(event.target.value ? Number(event.target.value) : null)}
            className="max-w-xs"
          >
            <option value="">{t("quick.accountAuto")}</option>
            {(accounts ?? []).map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </Select>
          <p className="text-xs text-text-muted">{t("quick.accountHint")}</p>
        </div>

        <div className="space-y-1 text-xs text-text-muted">
          <p>{t("quick.howTo")}</p>
          <p>{t("quick.server", { server })}</p>
        </div>
      </CardContent>
    </Card>
  );
}
