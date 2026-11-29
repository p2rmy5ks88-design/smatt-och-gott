import { callable, definePlugin, toaster } from "@decky/api";
import { ButtonItem, Field, PanelSection, PanelSectionRow, ToggleField, staticClasses } from "@decky/ui";
import { useEffect, useState } from "react";
import { FaGamepad } from "react-icons/fa";

type Result = { ok: boolean; error?: string };
type Check = { name: string; ok: boolean; detail: string };

const sendRetroArch = callable<[command: string], Result>("retroarch_command");
const getHotkeys = callable<[], string[]>("hotkeys");
const runSelftest = callable<[], { ok: boolean; checks?: Check[]; error?: string }>("selftest");
const getNetwork = callable<[], boolean>("get_network_commands");
const setNetwork = callable<[enabled: boolean], Result>("set_network_commands");
const getStatus = callable<[], { installed: boolean; games?: number; error?: string }>("status");

const ACTIONS: [label: string, command: string][] = [
  ["Save state", "SAVE_STATE"],
  ["Load state", "LOAD_STATE"],
  ["Fast forward on/off", "FAST_FORWARD"],
  ["Screenshot", "SCREENSHOT"],
  ["Emulator menu", "MENU_TOGGLE"],
  ["Quit game", "QUIT"],
];

function Content() {
  const [hotkeys, setHotkeys] = useState<string[]>([]);
  const [status, setStatus] = useState<{ installed: boolean; games?: number; error?: string } | null>(null);
  const [checking, setChecking] = useState(false);
  const [checks, setChecks] = useState<Check[] | null>(null);
  const [network, setNetworkState] = useState(false);

  useEffect(() => {
    getStatus().then(setStatus).catch(() => setStatus({ installed: false }));
    getHotkeys().then(setHotkeys).catch(() => setHotkeys([]));
    getNetwork().then(setNetworkState).catch(() => setNetworkState(false));
  }, []);

  const act = async (label: string, command: string) => {
    const r = await sendRetroArch(command);
    if (!r.ok) {
      toaster.toast({ title: "DeckPlay", body: r.error ?? `${label} didn't work` });
    }
  };

  const check = async () => {
    setChecking(true);
    const r = await runSelftest();
    setChecks(r.checks ?? [{ name: "Install check", ok: false, detail: r.error ?? "No answer" }]);
    setChecking(false);
  };

  if (status && !status.installed) {
    return (
      <PanelSection title="DeckPlay">
        <PanelSectionRow>
          <Field label="DeckPlay isn't installed" description={status.error ?? "Install the DeckPlay app first."} />
        </PanelSectionRow>
      </PanelSection>
    );
  }

  return (
    <>
      <PanelSection title="In game (RetroArch consoles)">
        <PanelSectionRow>
          <ToggleField
            label="Buttons in this panel"
            description="Lets this panel send commands to RetroArch. RetroArch then also accepts them from other devices on your Wi-Fi. Applies from the next game."
            checked={network}
            onChange={async (on: boolean) => {
              setNetworkState(on);
              const r = await setNetwork(on);
              if (r && r.ok === false) {
                setNetworkState(!on);
                toaster.toast({ title: "DeckPlay", body: r.error ?? "Couldn't change the setting" });
              }
            }}
          />
        </PanelSectionRow>
        {network && ACTIONS.map(([label, command]) => (
          <PanelSectionRow key={command}>
            <ButtonItem layout="below" onClick={() => act(label, command)}>
              {label}
            </ButtonItem>
          </PanelSectionRow>
        ))}
        {!network && (
          <PanelSectionRow>
            <Field label="Use the hotkeys below instead" />
          </PanelSectionRow>
        )}
      </PanelSection>
      <PanelSection title="Hotkeys · every console">
        {hotkeys.map((h) => (
          <PanelSectionRow key={h}>
            <Field label={h} />
          </PanelSectionRow>
        ))}
      </PanelSection>
      <PanelSection title="Install">
        {status?.games !== undefined && (
          <PanelSectionRow>
            <Field label="Games in DeckPlay" description={String(status.games)} />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={checking} onClick={check}>
            {checking ? "Checking…" : "Check my install"}
          </ButtonItem>
        </PanelSectionRow>
        {checks?.map((c) => (
          <PanelSectionRow key={c.name}>
            <Field label={`${c.ok ? "OK" : "Problem"}: ${c.name}`} description={c.ok ? undefined : c.detail} />
          </PanelSectionRow>
        ))}
      </PanelSection>
    </>
  );
}

export default definePlugin(() => ({
  name: "DeckPlay",
  titleView: <div className={staticClasses.Title}>DeckPlay</div>,
  content: <Content />,
  icon: <FaGamepad />,
}));
