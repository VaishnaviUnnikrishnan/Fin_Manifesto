import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export const useAuthStore = create(
  persist(
    (set) => ({
      token:   null,
      user:    null,
      company: null,
      peers:   [],
      setAuth: (token, user, company, peers) =>
        set({ token, user, company, peers }),
      logout: () =>
        set({ token: null, user: null, company: null, peers: [] }),
    }),
    { name: 'finmanifesto-auth' }
  )
)
