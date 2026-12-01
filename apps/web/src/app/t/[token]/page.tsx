import { TransporterView } from "@/components/transporter/TransporterView";
import en from "../../../../messages/en.json";
import hi from "../../../../messages/hi.json";

export const metadata = { title: "Freight Audit · Bill status" };

// No login: the token identifies the bill. Mock resolves any token to the demo bill.
export default function TransporterPage() {
  return <TransporterView messages={{ en, hi }} />;
}
