/** Supplier links: only http(s) addresses are stored and turned into links,
 * so a pasted "javascript:" or similar can never run when clicked. */
const WEB_URL = /^https?:\/\/[^\s/?#]+\S*$/i;

/** Trims what the user typed and adds https:// when they pasted a bare
 * address like "shop.example.com/item". Empty input means "no link". */
export function normalizeWebUrl(raw: string): string | null {
  const value = raw.trim();
  if (!value) return null;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value)) return value;
  return `https://${value}`;
}

export function isWebUrl(value: string | null | undefined): value is string {
  return !!value && WEB_URL.test(value);
}

/** Short label for a link: its site name without "www.", e.g. "avito.ru". */
export function linkLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./i, "");
  } catch {
    return url;
  }
}
