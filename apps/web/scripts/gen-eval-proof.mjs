import { readFile, writeFile } from "node:fs/promises";

const result = async (name) => {
  const file = new URL(`../../api/eval/results/${name}.json`, import.meta.url);
  const { env, summary } = JSON.parse(await readFile(file, "utf8"));
  if (env.OFFLINE_MODE !== "0") throw new Error(`${name} is not an online evaluation`);
  return summary;
};

const [baseline, a7] = await Promise.all([result("sie-default"), result("sie-default-a7")]);
const tally = ({ correct, total }) => ({ correct, total });
const proof = {
  baseline: tally(baseline.case_pass),
  a7: tally(a7.case_pass),
  a7Payable: tally(a7.payable.case_totals),
};
await writeFile(new URL("../src/lib/eval-proof.json", import.meta.url), JSON.stringify(proof, null, 2) + "\n");
