import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { spacing } from "../../theme/theme";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

type BlobTextComposerProps = {
  onSend: (text: string) => Promise<void>;
};

export function BlobTextComposer({ onSend }: BlobTextComposerProps) {
  const [text, setText] = useState("");
  const [isSending, setIsSending] = useState(false);
  const canSend = Boolean(text.trim()) && !isSending;

  const submit = async () => {
    const message = text.trim();
    if (!message || isSending) {
      return;
    }

    setIsSending(true);
    setText("");
    try {
      await onSend(message);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <View style={styles.composer}>
      <Input
        autoCapitalize="sentences"
        autoCorrect
        compact
        editable={!isSending}
        onChangeText={setText}
        onSubmitEditing={submit}
        placeholder="type to Blob"
        returnKeyType="send"
        value={text}
      />
      <Button
        accessibilityLabel="Send message"
        disabled={!canSend}
        fullWidth
        label={isSending ? "wait" : "send"}
        onPress={submit}
        tone="green"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  composer: {
    gap: spacing.sm,
    width: "100%"
  }
});
