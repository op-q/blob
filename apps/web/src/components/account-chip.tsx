type AccountChipProps = {
  email: string | null;
  isSignedIn: boolean;
  onSignOut: () => void;
};

export function AccountChip({ email, isSignedIn, onSignOut }: AccountChipProps) {
  if (!isSignedIn) {
    return <p className="account-chip">not signed in</p>;
  }

  return (
    <div className="account-chip account-chip--signed-in">
      <span>{email}</span>
      <button onClick={onSignOut} type="button">
        logout
      </button>
    </div>
  );
}
