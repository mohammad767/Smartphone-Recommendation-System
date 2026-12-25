"use client";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { toast } from "sonner";
type Selection = {
  ids: number[];
  toggle: (id: number) => void;
  clear: () => void;
};
export const useCompare = create<Selection>()(
  persist(
    (set, get) => ({
      ids: [],
      clear: () => set({ ids: [] }),
      toggle: (id) => {
        const ids = get().ids;
        if (ids.includes(id)) set({ ids: ids.filter((i) => i !== id) });
        else if (ids.length < 4) set({ ids: [...ids, id] });
        else toast.error("حداکثر ۴ گوشی را می‌توانید مقایسه کنید.");
      },
    }),
    { name: "gooshiyar-compare", skipHydration: true },
  ),
);
