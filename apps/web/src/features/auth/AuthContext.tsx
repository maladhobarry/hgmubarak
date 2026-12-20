import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, setSessionLostHandler } from "../../lib/api";
import type { Me } from "./types";

export type LogoutReason = "manual" | "expired";

type AuthState = {
  /** `undefined` pendant la vérification de départ, `null` si personne n'est connecté. */
  me: Me | null | undefined;
  /** Pourquoi on est revenu à l'écran de connexion. */
  reason: LogoutReason | null;
  signIn: (me: Me) => void;
  signOut: (reason?: LogoutReason) => Promise<void>;
  update: (me: Me) => void;
};

const AuthContext = createContext<AuthState | null>(null);

const ACTIVITY_EVENTS = ["pointerdown", "keydown", "touchstart", "wheel"] as const;

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [reason, setReason] = useState<LogoutReason | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const signIn = useCallback((value: Me) => {
    setReason(null);
    setMe(value);
  }, []);

  const signOut = useCallback(async (why: LogoutReason = "manual") => {
    setMe(null);
    setReason(why);
    try {
      await api.post("/auth/deconnexion");
    } catch {
      // Le serveur ferme de toute façon la session à l'expiration : rien d'autre à faire.
    }
  }, []);

  // Vérifie au démarrage si une session est déjà ouverte (synchronisation avec le serveur).
  useEffect(() => {
    let cancelled = false;
    api
      .get<Me>("/auth/moi")
      .then((value) => !cancelled && setMe(value))
      .catch(() => !cancelled && setMe(null));
    return () => {
      cancelled = true;
    };
  }, []);

  // Un 401 sur une route métier : la session a expiré côté serveur.
  useEffect(() => {
    setSessionLostHandler(() => {
      setMe(null);
      setReason("expired");
    });
    return () => setSessionLostHandler(null);
  }, []);

  // Après la durée d'inactivité, retour à l'écran de connexion : rien ne reste affiché
  // sur un appareil laissé sans surveillance dans la boutique.
  useEffect(() => {
    if (!me) {
      return undefined;
    }
    const delay = me.idle_minutes * 60_000;
    const restart = () => {
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => void signOut("expired"), delay);
    };
    restart();
    for (const name of ACTIVITY_EVENTS) {
      window.addEventListener(name, restart, { passive: true });
    }
    return () => {
      window.clearTimeout(timer.current);
      for (const name of ACTIVITY_EVENTS) {
        window.removeEventListener(name, restart);
      }
    };
  }, [me, signOut]);

  const value = useMemo(() => ({ me, reason, signIn, signOut, update: setMe }), [me, reason, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth doit être utilisé dans <AuthProvider>");
  }
  return value;
}
