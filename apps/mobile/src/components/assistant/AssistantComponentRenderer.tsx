import type { AssistantComponent } from "../../types/blob";
import { ActionPromptComponent } from "./ActionPromptComponent";
import { StatusComponent } from "./StatusComponent";
import { TextComponent } from "./TextComponent";

type AssistantComponentRendererProps = {
  component: AssistantComponent;
  onAction: (component: AssistantComponent) => void;
};

export function AssistantComponentRenderer({
  component,
  onAction
}: AssistantComponentRendererProps) {
  switch (component.kind) {
    case "text":
      return <TextComponent component={component} />;
    case "status":
      return <StatusComponent component={component} />;
    case "action_prompt":
      return (
        <ActionPromptComponent
          component={component}
          onPress={() => onAction(component)}
        />
      );
  }

  return null;
}
