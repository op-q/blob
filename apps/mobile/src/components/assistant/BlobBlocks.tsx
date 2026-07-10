import { StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, typography } from "../../theme/theme";
import type { BlobBlock } from "../../types/blob";

type BlobBlockFeedProps = {
  blocks: BlobBlock[];
};

// First real renderer for the server's `blocks` channel (AGENTS.md Response
// Contract). Read-only cards, no tap-to-expand yet — that lands with a real
// news source in Phase 2 of docs/plans/morning-briefing-plan-2026-07-08.md.
export function BlobBlockFeed({ blocks }: BlobBlockFeedProps) {
  if (blocks.length === 0) {
    return null;
  }

  return (
    <View style={styles.feed}>
      {blocks.map((block, index) => (
        <BlobBlockCard block={block} key={`${block.kind}-${index}`} />
      ))}
    </View>
  );
}

function BlobBlockCard({ block }: { block: BlobBlock }) {
  switch (block.kind) {
    case "news_card":
      return (
        <View style={styles.card}>
          <Text numberOfLines={2} style={styles.title}>
            {block.title}
          </Text>
          <Text style={styles.body}>{block.summary}</Text>
          {block.source ? (
            <Text numberOfLines={1} style={styles.meta}>
              {block.source}
              {block.publishedAt ? ` · ${block.publishedAt}` : ""}
            </Text>
          ) : null}
        </View>
      );
    case "meter": {
      const ratio = block.max > 0 ? Math.min(1, Math.max(0, block.value / block.max)) : 0;
      return (
        <View style={styles.card}>
          <Text style={styles.title}>{block.label}</Text>
          <View style={styles.meterTrack}>
            <View style={[styles.meterFill, { width: `${Math.round(ratio * 100)}%` }]} />
          </View>
          <Text style={styles.meta}>
            {block.value}
            {block.unit ? ` ${block.unit}` : ""} / {block.max}
            {block.unit ? ` ${block.unit}` : ""}
          </Text>
        </View>
      );
    }
    case "stat":
      return (
        <View style={styles.card}>
          <Text style={styles.meta}>{block.label}</Text>
          <Text style={styles.statValue}>{block.value}</Text>
          {block.trend ? <Text style={styles.body}>{block.trend}</Text> : null}
        </View>
      );
    case "feed":
      return (
        <View style={styles.section}>
          {block.title ? <Text style={styles.title}>{block.title}</Text> : null}
          <BlobBlockFeed blocks={block.children} />
        </View>
      );
    default:
      return null;
  }
}

const styles = StyleSheet.create({
  body: {
    color: colors.muted,
    fontFamily: typography.family.regular,
    fontSize: typography.sizeSmall,
    letterSpacing: typography.letterSpacing,
    lineHeight: 20
  },
  card: {
    borderColor: colors.border,
    borderRadius: radius.primary,
    borderWidth: 1,
    gap: spacing.xs,
    padding: spacing.lg,
    width: "100%"
  },
  feed: {
    gap: spacing.md,
    width: "100%"
  },
  meta: {
    color: colors.muted,
    fontFamily: typography.family.medium,
    fontSize: typography.sizeMicro,
    letterSpacing: typography.letterSpacing
  },
  meterFill: {
    backgroundColor: colors.card,
    borderRadius: radius.circle,
    height: "100%"
  },
  meterTrack: {
    backgroundColor: colors.field,
    borderRadius: radius.circle,
    height: 6,
    overflow: "hidden",
    width: "100%"
  },
  section: {
    gap: spacing.md,
    width: "100%"
  },
  statValue: {
    color: colors.textDark,
    fontFamily: typography.family.semiBold,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacing,
    lineHeight: 22
  },
  title: {
    color: colors.textDark,
    fontFamily: typography.family.semiBold,
    fontSize: typography.sizeBase,
    letterSpacing: typography.letterSpacing,
    lineHeight: 22
  }
});
