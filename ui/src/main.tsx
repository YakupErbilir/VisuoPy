import React from "react";
import ReactDOM from "react-dom/client";
import * as Tooltip from "@radix-ui/react-tooltip";
import { App } from "./App";
import { WorkbenchProvider } from "./context/WorkbenchContext";
import { I18nProvider } from "./i18n";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <I18nProvider initialLang="tr">
      <WorkbenchProvider>
        <Tooltip.Provider delayDuration={180}>
          <App />
        </Tooltip.Provider>
      </WorkbenchProvider>
    </I18nProvider>
  </React.StrictMode>
);
