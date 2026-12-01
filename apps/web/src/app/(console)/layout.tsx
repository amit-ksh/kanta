import { ConsoleNav } from "@/components/console/ConsoleNav";

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <ConsoleNav />
      <main className="flex min-w-0 flex-1 flex-col">{children}</main>
    </div>
  );
}
