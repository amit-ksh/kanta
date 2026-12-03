"use client";

import { createContext, useContext } from "react";

export type SessionUser = { username: string; display_name: string };
const SessionContext = createContext<SessionUser | undefined>(undefined);

export const SessionProvider = ({ user, children }: { user?: SessionUser; children: React.ReactNode }) =>
  <SessionContext.Provider value={user}>{children}</SessionContext.Provider>;

/** The logged-in user (undefined when the API runs with auth disabled). Approvals are recorded under this name by the API. */
export const useSessionUser = () => useContext(SessionContext);
