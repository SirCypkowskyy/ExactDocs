import { Check, Copy, Plug } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { codeWell } from "@/shared/config/recipes";
import { common, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Code } from "@/shared/ui/code/code";
import { messages } from "../messages";

/** The MCP client config for this server, with a placeholder where the token goes. */
function mcpConfig(origin: string): string {
  return JSON.stringify(
    {
      mcpServers: {
        exactdocs: {
          type: "http", // Claude Code skips a server with a url and no type
          url: `${origin}/mcp`,
          headers: { Authorization: "Bearer exd_YOUR_TOKEN" },
        },
      },
    },
    null,
    2,
  );
}

/** A ready-to-paste client config: the real server address, a placeholder token, one-click copy. */
export function McpConfig({ className }: { className?: string }) {
  const t = useMessages(messages).config;
  const c = useMessages(common);
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const config = mcpConfig(window.location.origin);

  async function copy() {
    try {
      await navigator.clipboard.writeText(config);
      setCopied(true);
      toast.success(t.copied, { description: t.copiedHint });
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error(t.copyFailed);
    }
  }

  return (
    <div data-tour="mcp-config" className={className}>
      <div className="flex items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 text-body font-medium">
          <Plug aria-hidden="true" className="size-4 text-muted-foreground" />
          {t.heading}
        </h3>
        <Button
          variant="outline"
          size="sm"
          aria-label={copied ? t.copied : t.copyConfig}
          onClick={copy}
        >
          {copied ? (
            <Check aria-hidden="true" data-icon-motion="draw" />
          ) : (
            <Copy aria-hidden="true" data-icon-motion="pop" />
          )}
          {copied ? c.copied : c.copy}
        </Button>
      </div>
      <p className="mt-1 text-body text-muted-foreground">{t.description}</p>
      <section
        aria-label={t.label}
        // biome-ignore lint/a11y/noNoninteractiveTabindex: a snippet wider than the screen scrolls
        tabIndex={0}
        className="mt-3 overflow-x-auto rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <pre className={cn(codeWell, "w-max min-w-full whitespace-pre")}>
          <Code code={config} language="json" />
        </pre>
      </section>
    </div>
  );
}
