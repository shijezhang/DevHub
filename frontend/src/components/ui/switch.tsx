import * as SwitchPrimitive from "@radix-ui/react-switch";
import type { ComponentPropsWithoutRef, ElementRef } from "react";
import { forwardRef } from "react";
import { cn } from "@/lib/utils";

export const Switch = forwardRef<
  ElementRef<typeof SwitchPrimitive.Root>,
  ComponentPropsWithoutRef<typeof SwitchPrimitive.Root>
>(({ className, ...props }, ref) => (
  <SwitchPrimitive.Root
    ref={ref}
    className={cn(
      "relative h-5 w-9 shrink-0 rounded-full border border-white/10 bg-ink-700 transition data-[state=checked]:border-accent/50 data-[state=checked]:bg-accent/30 disabled:opacity-40",
      className,
    )}
    {...props}
  >
    <SwitchPrimitive.Thumb className="block h-3.5 w-3.5 translate-x-0.5 rounded-full bg-slate-400 transition-transform data-[state=checked]:translate-x-[18px] data-[state=checked]:bg-accent" />
  </SwitchPrimitive.Root>
));
Switch.displayName = "Switch";
