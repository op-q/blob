import {
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View
} from "react-native";

import { borders, colors, radius, spacing, typography } from "../../theme/theme";
import type { BlobLastTurn } from "../../features/assistant/useBlobSession";
import { BlobBlockFeed } from "./BlobBlocks";

type BlobTurnPanelProps = {
  turn: BlobLastTurn | null;
};

export function BlobTurnPanel({ turn }: BlobTurnPanelProps) {
  const { height } = useWindowDimensions();

  if (!turn || (!turn.userText && !turn.blobText && !turn.content && turn.blocks.length === 0)) {
    return null;
  }

  return (
    <View style={styles.panel}>
      <ScrollView
        nestedScrollEnabled
        showsVerticalScrollIndicator={false}
        style={[styles.body, { maxHeight: Math.round(height * 0.45) }]}
        contentContainerStyle={styles.bodyContent}
      >
        {turn.userText ? (
          <Text numberOfLines={3} style={styles.userText}>
            {turn.userText}
          </Text>
        ) : null}
        {turn.blobText ? (
          <Text style={styles.blobText}>
            {turn.blobText}
          </Text>
        ) : null}
        {turn.content ? (
          <ScrollView
            horizontal
            nestedScrollEnabled
            showsHorizontalScrollIndicator={false}
            style={styles.contentBlock}
            contentContainerStyle={styles.contentBlockInner}
          >
            <Text style={styles.contentText}>
              {turn.content}
            </Text>
          </ScrollView>
        ) : null}
        {turn.blocks.length > 0 ? <BlobBlockFeed blocks={turn.blocks} /> : null}
        {turn.workStatus ? (
          <Text numberOfLines={2} style={styles.workText}>
            {turn.workStatus}
            {turn.workMessage ? ` · ${turn.workMessage}` : ""}
          </Text>
        ) : null}
        {turn.responseSource ? (
          <Text numberOfLines={1} style={styles.sourceText}>
            {turn.responseSource}
          </Text>
        ) : null}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    borderColor: colors.border,
    borderRadius: radius.primary,
    borderWidth: borders.xs,
    padding: spacing.lg,
    width: "100%"
  },
  body: {
    width: "100%"
  },
  bodyContent: {
    gap: spacing.sm
  },
  blobText: {
    color: colors.textDark,
    fontFamily: typography.family.semiBold,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacing,
    lineHeight: 22
  },
  contentBlock: {
    backgroundColor: colors.field,
    borderRadius: radius.primary,
    width: "100%"
  },
  contentBlockInner: {
    padding: spacing.md
  },
  // Server-formatted data: keep it monospaced and unwrapped so aligned
  // lists/tables read exactly as the server rendered them.
  contentText: {
    color: colors.textDark,
    fontFamily: typography.family.mono,
    fontSize: typography.sizeMicro,
    lineHeight: 18
  },
  sourceText: {
    color: colors.muted,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeMicro,
    letterSpacing: typography.letterSpacing
  },
  userText: {
    color: colors.muted,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacing,
    lineHeight: 20
  },
  workText: {
    color: colors.textDark,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacing,
    lineHeight: 20
  }
});
