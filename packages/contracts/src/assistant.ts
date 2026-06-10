import type { AssistantComponent } from "./component";
import type { FaceStateEvent } from "./face-state";

export type AssistantResponse = FaceStateEvent & {
  speech?: string;
  component?: AssistantComponent;
};
