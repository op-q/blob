import type { AssistantComponent } from "@nova/contracts";
import {
  Activity,
  Check,
  CreditCard,
  GitBranch,
  Mic2,
  Trash2,
  X
} from "lucide-react-native";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { colors } from "../../theme/colors";

type DynamicComponentHostProps = {
  component: AssistantComponent;
  onClose: () => void;
  onConfirmApproval: (confirmed: boolean) => void;
};

export function DynamicComponentHost({
  component,
  onClose,
  onConfirmApproval
}: DynamicComponentHostProps) {
  return (
    <View style={styles.sheet}>
      <View style={styles.handle} />
      <View style={styles.header}>
        <ComponentTitle component={component} />
        <Pressable
          accessibilityLabel="Close component"
          accessibilityRole="button"
          onPress={onClose}
          style={({ pressed }) => [styles.closeButton, pressed && styles.pressed]}
        >
          <X color={colors.muted} size={18} strokeWidth={2.4} />
        </Pressable>
      </View>
      {renderComponent(component, onConfirmApproval)}
    </View>
  );
}

function ComponentTitle({ component }: { component: AssistantComponent }) {
  const icon = component.kind;

  return (
    <View style={styles.titleRow}>
      {icon === "activity" ? <Activity color={colors.ink} size={18} /> : null}
      {icon === "approval" ? <Trash2 color={colors.danger} size={18} /> : null}
      {icon === "billing" ? <CreditCard color={colors.ink} size={18} /> : null}
      {icon === "integration" ? <GitBranch color={colors.ink} size={18} /> : null}
      {icon === "preference" ? <Mic2 color={colors.ink} size={18} /> : null}
      {icon === "task" ? <Check color={colors.ink} size={18} /> : null}
      <Text style={styles.title}>{titleForComponent(component)}</Text>
    </View>
  );
}

function titleForComponent(component: AssistantComponent) {
  switch (component.kind) {
    case "activity":
      return component.title;
    case "approval":
      return component.approval.title;
    case "billing":
      return "Billing";
    case "integration":
      return "GitHub";
    case "preference":
      return component.title;
    case "task":
      return "New task";
  }
}

function renderComponent(
  component: AssistantComponent,
  onConfirmApproval: (confirmed: boolean) => void
) {
  switch (component.kind) {
    case "activity":
      return (
        <View style={styles.list}>
          {component.events.map((event) => (
            <View key={event.id} style={styles.activityItem}>
              <View style={[styles.dot, toneStyle(event.tone)]} />
              <View style={styles.itemText}>
                <Text style={styles.itemTitle}>{event.title}</Text>
                {event.detail ? <Text style={styles.itemDetail}>{event.detail}</Text> : null}
              </View>
            </View>
          ))}
        </View>
      );
    case "approval":
      return (
        <View style={styles.block}>
          <Text style={styles.body}>{component.approval.description}</Text>
          <View style={styles.actionRow}>
            <Pressable
              accessibilityLabel={component.approval.cancelLabel}
              accessibilityRole="button"
              onPress={() => onConfirmApproval(false)}
              style={({ pressed }) => [styles.secondaryButton, pressed && styles.pressed]}
            >
              <X color={colors.ink} size={18} strokeWidth={2.4} />
              <Text style={styles.secondaryLabel}>{component.approval.cancelLabel}</Text>
            </Pressable>
            <Pressable
              accessibilityLabel={component.approval.confirmLabel}
              accessibilityRole="button"
              onPress={() => onConfirmApproval(true)}
              style={({ pressed }) => [styles.dangerButton, pressed && styles.pressed]}
            >
              <Trash2 color={colors.surface} size={18} strokeWidth={2.4} />
              <Text style={styles.dangerLabel}>{component.approval.confirmLabel}</Text>
            </Pressable>
          </View>
        </View>
      );
    case "billing":
      return (
        <View style={styles.block}>
          <View style={styles.metricRow}>
            <Text style={styles.metricLabel}>Plan</Text>
            <Text style={styles.metricValue}>{component.planName}</Text>
          </View>
          <View style={styles.metricRow}>
            <Text style={styles.metricLabel}>Status</Text>
            <Text style={styles.metricValue}>{component.status.replace("_", " ")}</Text>
          </View>
          <Text style={styles.body}>{component.renewalLabel}</Text>
        </View>
      );
    case "integration":
      return (
        <View style={styles.block}>
          <Text style={styles.body}>
            {component.status === "connected"
              ? "GitHub is connected."
              : "Nova can connect GitHub when you approve it."}
          </Text>
          <Pressable
            accessibilityLabel="Connect GitHub"
            accessibilityRole="button"
            style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]}
          >
            <GitBranch color={colors.surface} size={18} strokeWidth={2.4} />
            <Text style={styles.primaryLabel}>Connect GitHub</Text>
          </Pressable>
        </View>
      );
    case "preference":
      return (
        <View style={styles.block}>
          <Text style={styles.body}>{component.currentValue}</Text>
          {component.options ? (
            <View style={styles.optionRow}>
              {component.options.map((option) => (
                <Pressable key={option} style={styles.option}>
                  <Text style={styles.optionText}>{option}</Text>
                </Pressable>
              ))}
            </View>
          ) : (
            <TextInput
              accessibilityLabel="Preference value"
              defaultValue={component.currentValue}
              placeholderTextColor={colors.faint}
              style={styles.textField}
            />
          )}
        </View>
      );
    case "task":
      return (
        <View style={styles.block}>
          <TextInput
            accessibilityLabel="Task title"
            defaultValue={component.draftTitle}
            placeholder="Task title"
            placeholderTextColor={colors.faint}
            style={styles.textField}
          />
          <Pressable
            accessibilityLabel="Create task"
            accessibilityRole="button"
            style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]}
          >
            <Check color={colors.surface} size={18} strokeWidth={2.4} />
            <Text style={styles.primaryLabel}>Create task</Text>
          </Pressable>
        </View>
      );
  }
}

function toneStyle(tone: "neutral" | "success" | "warning" | "danger") {
  switch (tone) {
    case "success":
      return { backgroundColor: colors.success };
    case "warning":
      return { backgroundColor: colors.warning };
    case "danger":
      return { backgroundColor: colors.danger };
    default:
      return { backgroundColor: colors.faint };
  }
}

const styles = StyleSheet.create({
  sheet: {
    backgroundColor: colors.surface,
    borderColor: colors.line,
    borderRadius: 24,
    borderWidth: 1,
    marginHorizontal: 16,
    padding: 14,
    shadowColor: colors.ink,
    shadowOffset: { height: 10, width: 0 },
    shadowOpacity: 0.06,
    shadowRadius: 24
  },
  handle: {
    alignSelf: "center",
    backgroundColor: colors.line,
    borderRadius: 999,
    height: 4,
    marginBottom: 12,
    width: 34
  },
  header: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 10
  },
  titleRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  title: {
    color: colors.ink,
    fontSize: 17,
    fontWeight: "600",
    letterSpacing: 0,
    lineHeight: 24
  },
  closeButton: {
    alignItems: "center",
    borderRadius: 999,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  pressed: {
    opacity: 0.75
  },
  list: {
    gap: 12,
    paddingBottom: 2
  },
  activityItem: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10
  },
  dot: {
    borderRadius: 999,
    height: 8,
    marginTop: 7,
    width: 8
  },
  itemText: {
    flex: 1
  },
  itemTitle: {
    color: colors.ink,
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 21
  },
  itemDetail: {
    color: colors.muted,
    fontSize: 13,
    lineHeight: 19,
    marginTop: 1
  },
  block: {
    gap: 14
  },
  body: {
    color: colors.muted,
    fontSize: 15,
    lineHeight: 22
  },
  actionRow: {
    flexDirection: "row",
    gap: 10
  },
  primaryButton: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: colors.ink,
    borderRadius: 999,
    flexDirection: "row",
    gap: 8,
    minHeight: 44,
    paddingHorizontal: 16
  },
  primaryLabel: {
    color: colors.surface,
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 20
  },
  secondaryButton: {
    alignItems: "center",
    backgroundColor: colors.softLine,
    borderRadius: 999,
    flex: 1,
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    minHeight: 44,
    paddingHorizontal: 14
  },
  secondaryLabel: {
    color: colors.ink,
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 20
  },
  dangerButton: {
    alignItems: "center",
    backgroundColor: colors.danger,
    borderRadius: 999,
    flex: 1,
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    minHeight: 44,
    paddingHorizontal: 14
  },
  dangerLabel: {
    color: colors.surface,
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 20
  },
  metricRow: {
    alignItems: "center",
    borderBottomColor: colors.softLine,
    borderBottomWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingBottom: 10
  },
  metricLabel: {
    color: colors.muted,
    fontSize: 14,
    lineHeight: 20
  },
  metricValue: {
    color: colors.ink,
    fontSize: 15,
    fontWeight: "600",
    lineHeight: 20,
    textTransform: "capitalize"
  },
  optionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8
  },
  option: {
    backgroundColor: colors.softLine,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 8
  },
  optionText: {
    color: colors.ink,
    fontSize: 14,
    lineHeight: 18
  },
  textField: {
    borderColor: colors.line,
    borderRadius: 16,
    borderWidth: 1,
    color: colors.ink,
    fontSize: 16,
    lineHeight: 22,
    minHeight: 46,
    paddingHorizontal: 14,
    paddingVertical: 10
  }
});
