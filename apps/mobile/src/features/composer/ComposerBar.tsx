import type { ReactNode } from "react";
import { useState } from "react";
import { Bold, Code2, Italic, List, Mic, SendHorizontal } from "lucide-react-native";
import type { NativeSyntheticEvent, TextInputSelectionChangeEventData } from "react-native";
import { Pressable, StyleSheet, TextInput, View } from "react-native";
import { colors } from "../../theme/colors";

type ComposerBarProps = {
  onChangeText: (value: string) => void;
  onPressMic: () => void;
  onSubmit: () => void;
  value: string;
};

export function ComposerBar({
  onChangeText,
  onPressMic,
  onSubmit,
  value
}: ComposerBarProps) {
  const hasText = value.trim().length > 0;
  const [selection, setSelection] = useState({ end: 0, start: 0 });

  function handleSelectionChange(
    event: NativeSyntheticEvent<TextInputSelectionChangeEventData>
  ) {
    setSelection(event.nativeEvent.selection);
  }

  function wrapSelection(before: string, after = before) {
    const start = Math.min(selection.start, selection.end);
    const end = Math.max(selection.start, selection.end);
    const selected = value.slice(start, end);
    const nextSelected = selected.length > 0 ? selected : "";
    const nextValue =
      value.slice(0, start) + before + nextSelected + after + value.slice(end);

    onChangeText(nextValue);
    setSelection({
      end: start + before.length + nextSelected.length,
      start: start + before.length
    });
  }

  function prefixList() {
    const start = Math.min(selection.start, selection.end);
    const end = Math.max(selection.start, selection.end);
    const selected = value.slice(start, end) || value;
    const nextSelected = selected
      .split("\n")
      .map((line) => (line.startsWith("- ") ? line : `- ${line}`))
      .join("\n");

    if (selected === value) {
      onChangeText(nextSelected);
      setSelection({ end: nextSelected.length, start: nextSelected.length });
      return;
    }

    const nextValue = value.slice(0, start) + nextSelected + value.slice(end);
    onChangeText(nextValue);
    setSelection({ end: start + nextSelected.length, start });
  }

  return (
    <View style={styles.wrap}>
      <View style={styles.toolbar}>
        <ComposerIcon label="Bold" onPress={() => wrapSelection("**")}>
          <Bold color={colors.muted} size={17} strokeWidth={2.4} />
        </ComposerIcon>
        <ComposerIcon label="Italic" onPress={() => wrapSelection("_")}>
          <Italic color={colors.muted} size={17} strokeWidth={2.4} />
        </ComposerIcon>
        <ComposerIcon label="List" onPress={prefixList}>
          <List color={colors.muted} size={17} strokeWidth={2.4} />
        </ComposerIcon>
        <ComposerIcon label="Code" onPress={() => wrapSelection("`")}>
          <Code2 color={colors.muted} size={17} strokeWidth={2.4} />
        </ComposerIcon>
      </View>
      <View style={styles.inputRow}>
        <TextInput
          accessibilityLabel="Message Nova"
          multiline
          onChangeText={onChangeText}
          onSelectionChange={handleSelectionChange}
          placeholder="Ask Nova"
          placeholderTextColor={colors.faint}
          returnKeyType="send"
          selection={selection}
          style={styles.input}
          value={value}
        />
        <Pressable
          accessibilityLabel={hasText ? "Send" : "Talk"}
          accessibilityRole="button"
          onPress={hasText ? onSubmit : onPressMic}
          style={({ pressed }) => [styles.sendButton, pressed && styles.pressed]}
        >
          {hasText ? (
            <SendHorizontal color={colors.surface} size={19} strokeWidth={2.4} />
          ) : (
            <Mic color={colors.surface} size={19} strokeWidth={2.4} />
          )}
        </Pressable>
      </View>
    </View>
  );
}

function ComposerIcon({
  children,
  label,
  onPress
}: {
  children: ReactNode;
  label: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      accessibilityLabel={label}
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.toolButton, pressed && styles.toolPressed]}
    >
      {children}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrap: {
    backgroundColor: colors.surface,
    borderColor: colors.line,
    borderRadius: 24,
    borderWidth: 1,
    marginHorizontal: 16,
    marginTop: 10,
    padding: 8,
    shadowColor: colors.ink,
    shadowOffset: { height: 8, width: 0 },
    shadowOpacity: 0.06,
    shadowRadius: 18
  },
  toolbar: {
    flexDirection: "row",
    gap: 2,
    paddingBottom: 3
  },
  toolButton: {
    alignItems: "center",
    borderRadius: 999,
    height: 32,
    justifyContent: "center",
    width: 32
  },
  toolPressed: {
    backgroundColor: colors.softLine
  },
  inputRow: {
    alignItems: "flex-end",
    flexDirection: "row",
    gap: 8
  },
  input: {
    color: colors.ink,
    flex: 1,
    fontSize: 16,
    lineHeight: 22,
    maxHeight: 112,
    minHeight: 42,
    paddingHorizontal: 8,
    paddingVertical: 9
  },
  sendButton: {
    alignItems: "center",
    backgroundColor: colors.ink,
    borderRadius: 999,
    height: 42,
    justifyContent: "center",
    width: 42
  },
  pressed: {
    opacity: 0.76
  }
});
