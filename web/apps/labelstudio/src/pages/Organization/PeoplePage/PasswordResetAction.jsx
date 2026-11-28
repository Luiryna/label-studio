import { useRef, useState } from "react";
import { useStepUp } from "@humansignal/app-common/components/step-up/step-up-provider";
import { stepUpChallengeOf } from "@humansignal/core";
import { Button, Input, ModalWindow } from "@humansignal/ui";
import { API } from "../../../providers/ApiProvider";

export const PasswordResetAction = ({ user, organizationId }) => {
  const withStepUp = useStepUp();
  const trigger = useRef(null);
  const linkInput = useRef(null);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [link, setLink] = useState(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  function close() {
    setOpen(false);
    setLink(null);
    setCopied(false);
    setError("");
  }

  async function createLink() {
    setCreating(true);
    setError("");
    try {
      const csrfToken = document.querySelector('#logout-form input[name="csrfmiddlewaretoken"]')?.value;
      if (!csrfToken) throw new Error("CSRF token is unavailable");
      const result = await withStepUp("Create a password reset link", () =>
        API.invoke(
          "createMemberPasswordResetLink",
          { pk: organizationId, userPk: user.id },
          { headers: { "X-CSRFToken": csrfToken } },
        ),
      );
      if (result?.$meta?.status === 201 && result.reset_path) {
        setLink({ url: new URL(result.reset_path, location.origin).href, minutes: result.expires_in / 60 });
      } else if (!stepUpChallengeOf(result)) {
        setError("Couldn’t create a password reset link. Refresh the member list and try again.");
      }
    } catch {
      setError("Couldn’t create a password reset link. Try again.");
    } finally {
      setCreating(false);
    }
  }

  async function copyLink() {
    setError("");
    try {
      await navigator.clipboard.writeText(link.url);
      setCopied(true);
    } catch {
      linkInput.current?.select();
      setError("Copy the link from the field above.");
    }
  }

  return (
    <>
      <Button ref={trigger} look="outlined" onClick={() => setOpen(true)}>
        Create password reset link
      </Button>
      <ModalWindow
        open={open}
        onOpenChange={(next) => !next && !creating && close()}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          trigger.current?.focus();
        }}
        title="Reset password"
        size="small"
        closeOnScrimClick={false}
        footer={
          <div className="flex gap-tight">
            <Button look="outlined" variant="neutral" disabled={creating} onClick={close}>
              {link ? "Done" : "Cancel"}
            </Button>
            {link ? (
              <Button onClick={copyLink}>{copied ? "Copied" : "Copy link"}</Button>
            ) : (
              <Button disabled={creating} waiting={creating} onClick={createLink}>
                Create reset link
              </Button>
            )}
          </div>
        }
      >
        <div className="flex flex-col gap-base">
          {link ? (
            <>
              <p>
                Share this link privately with <strong className="break-all">{user.email}</strong>. It expires in{" "}
                {link.minutes} minutes and can be used once.
              </p>
              <Input aria-label="Password reset link" ref={linkInput} value={link.url} readOnly />
            </>
          ) : (
            <p>
              Create a one-time link so <strong className="break-all">{user.email}</strong> can choose a new password.
            </p>
          )}
          {error && (
            <p role="alert" className="text-negative-content">
              {error}
            </p>
          )}
        </div>
      </ModalWindow>
    </>
  );
};
