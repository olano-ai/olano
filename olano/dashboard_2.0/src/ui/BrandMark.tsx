import { OlanoMark } from "./OlanoMark";

export function BrandIcon({ size = 18 }: { size?: number }) {
  return <OlanoMark size={size} />;
}

export function BrandWordmark({ className = "" }: { className?: string }) {
  return (
    <strong className={`brand-wordmark${className ? ` ${className}` : ""}`} translate="no">
      Olano AI<span aria-hidden="true">.</span>
    </strong>
  );
}
