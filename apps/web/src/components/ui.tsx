import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

type Tone = "error" | "ok" | "info";

const TONE_ICON: Record<Tone, IconName> = { error: "alert", ok: "check", info: "info" };

/** Message d'état. Les erreurs sont annoncées tout de suite aux lecteurs d'écran. */
export function Message({ tone, children }: { tone: Tone; children: ReactNode }) {
  const content = (
    <>
      <Icon name={TONE_ICON[tone]} size={20} />
      <span>{children}</span>
    </>
  );
  return tone === "error" ? (
    <p role="alert" className="ui-msg ui-msg--error">
      {content}
    </p>
  ) : (
    <output className={`ui-msg ui-msg--${tone}`}>{content}</output>
  );
}

type PageHeaderProps = { icon: IconName; title: string; subtitle?: string; aside?: ReactNode };

export function PageHeader({ icon, title, subtitle, aside }: PageHeaderProps) {
  return (
    <div className="ui-page-head">
      <div className="ui-page-title">
        <span className="ui-page-icon">
          <Icon name={icon} size={26} />
        </span>
        <div>
          <h1>{title}</h1>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      {aside}
    </div>
  );
}
