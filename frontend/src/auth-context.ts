import { createContext, useContext } from "react";
import type { Role, User } from "./types";

export interface AuthValue {
  user: User | null;
  loading: boolean;
  login: (u: string, p: string) => Promise<void>;
  logout: () => void;
  can: (...roles: Role[]) => boolean;
}

export const Ctx = createContext<AuthValue | null>(null);

export function useAuth() {
  const value = useContext(Ctx);
  if (!value) throw new Error("useAuth outside AuthProvider");
  return value;
}
