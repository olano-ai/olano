/** Both variants share the same outlined artwork. The SVG fragment selects dark ink reversal. */
export function Logo({ className }: { className?: string }) {
  return (
    <img
      className={className}
      src={new URL("../assets/logo.svg", import.meta.url).href}
      width={176}
      height={40}
      alt="Olano AI"
    />
  );
}
