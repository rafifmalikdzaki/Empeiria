import * as Pop from "@radix-ui/react-tooltip"
export const TooltipProvider = Pop.Provider
export const TooltipTrigger = Pop.Trigger
export const Tooltip = Pop.Root
export const TooltipContent = (props: React.ComponentProps<typeof Pop.Content>) => (
  <Pop.Portal>
    <Pop.Content {...props} sideOffset={7} className={"tip " + (props.className ?? "")} />
  </Pop.Portal>
)
