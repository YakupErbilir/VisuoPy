import { useWorkbench } from "../context/WorkbenchContext";

export function useDefaultFolders(): { defaultInput: string; defaultOutput: string } {
  const { activeProfile, preferences } = useWorkbench();
  const defaultInput = (
    activeProfile?.profile_defaults?.default_input_folder ||
    preferences.default_input_folder ||
    ""
  ).trim();
  const defaultOutput = (
    activeProfile?.profile_defaults?.default_output_folder ||
    preferences.default_output_folder ||
    ""
  ).trim();
  return { defaultInput, defaultOutput };
}
