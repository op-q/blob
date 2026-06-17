type AccountChipProps = {
  email: string | null;
  onSignOut: () => void;
};

export function AccountChip({ email, onSignOut }: AccountChipProps) {
  return (
    <div className="account-chip account-chip--signed-in">
      <span>{email}</span>
      <button onClick={onSignOut} type="button">
        logout
      </button>
    </div>
  );
}
