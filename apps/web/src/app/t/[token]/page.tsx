import { Providers } from "@/components/providers";
import { TransporterView } from "@/components/transporter/TransporterView";
import en from "../../../../messages/en.json";
import hi from "../../../../messages/hi.json";

export const metadata = { title: "Freight Audit · Bill status" };

// No login: the signed token identifies the bill. Only the namespaces this page uses reach the client.
const pick = (m: typeof en) => ({ t: m.t, verdict: m.verdict });

export default async function TransporterPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <Providers><TransporterView token={token} messages={{ en: pick(en), hi: pick(hi) }} /></Providers>;
}
