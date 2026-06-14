import { StyleSheet, View } from "react-native";

import { spacing } from "../../theme/theme";
import type { AssistantComponent } from "../../types/blob";
import { AssistantComponentRenderer } from "./AssistantComponentRenderer";

type AssistantSurfaceProps = {
  components: AssistantComponent[];
  onAction: (component: AssistantComponent) => void;
};

export function AssistantSurface({ components, onAction }: AssistantSurfaceProps) {
  return (
    <View style={styles.surface}>
      {components.map((component) => (
        <AssistantComponentRenderer
          component={component}
          key={component.id}
          onAction={onAction}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  surface: {
    alignSelf: "stretch",
    flexGrow: 1,
    gap: spacing.lg
  }
});
