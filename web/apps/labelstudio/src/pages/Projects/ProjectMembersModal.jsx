import { Badge, Button, Checkbox, ModalWindow, SearchInput, SegmentedControl, useToast } from "@humansignal/ui";
import { useEffect, useState } from "react";
import { API } from "../../providers/ApiProvider";

const memberFilters = [
  { value: "all", label: "All members" },
  { value: "current", label: "With access now" },
];

export const ProjectMembersModal = ({ project, onClose, onCloseAutoFocus }) => {
  const toast = useToast();
  const [members, setMembers] = useState(null);
  const [selected, setSelected] = useState(() => new Set());
  const [query, setQuery] = useState("");
  const [memberFilter, setMemberFilter] = useState("all");
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);

  useEffect(() => {
    let active = true;
    API.invoke("projectAccessMembers", { pk: project.id }).then((result) => {
      if (!active) return;
      if (!Array.isArray(result?.members)) {
        setLoadFailed(true);
        return;
      }

      setMembers(result.members);
      setSelected(new Set(result.members.filter((member) => member.assigned).map((member) => member.id)));
    });
    return () => {
      active = false;
    };
  }, [project.id]);

  const search = query.trim().normalize("NFC").toLocaleLowerCase();
  const searchTerms = search ? search.split(/\s+/) : [];
  const matches = members?.filter((member) => {
    const text = `${member.name} ${member.email}`.normalize("NFC").toLocaleLowerCase();
    return (memberFilter === "all" || member.assigned) && searchTerms.every((term) => text.includes(term));
  });
  const changed = members?.some((member) => member.assigned !== selected.has(member.id));
  const accessCount = `${selected.size} ${selected.size === 1 ? "member" : "members"}`;

  function toggleMember(id, checked) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  async function save() {
    setSaving(true);
    setSaveFailed(false);
    const result = await API.invoke(
      "saveProjectAccessMembers",
      { pk: project.id },
      {
        body: { user_ids: [...selected] },
      },
    );
    if (result?.$meta?.ok && !result.error) {
      toast?.show({ message: "Project access saved" });
      onClose();
      return;
    }
    setSaveFailed(true);
    setSaving(false);
  }

  return (
    <ModalWindow
      open
      size="small"
      title="Manage project access"
      description={project.title}
      trapFocus
      closeOnScrimClick={false}
      onOpenChange={(open) => !open && !saving && onClose()}
      onCloseAutoFocus={onCloseAutoFocus}
      footerClassName="flex-wrap"
      footerMeta={
        members?.length > 0 ? (
          <span role="status">
            {changed ? `${accessCount} with access after saving` : `${accessCount} with access`}
          </span>
        ) : undefined
      }
      footer={
        <div className="flex gap-tight">
          <Button look="outlined" variant="neutral" disabled={saving} onClick={onClose}>
            {changed ? "Cancel" : "Close"}
          </Button>
          <Button disabled={!changed || saving} onClick={save}>
            {saving ? "Saving…" : "Save access"}
          </Button>
        </div>
      }
    >
      {members === null ? (
        <p role={loadFailed ? "alert" : "status"}>
          {loadFailed ? "Couldn’t load project members. Reopen this window to try again." : "Loading members…"}
        </p>
      ) : members.length === 0 ? (
        <p className="text-neutral-content-subtler">
          There are no project managers or annotators in this organization.
        </p>
      ) : (
        <div className="flex flex-col gap-base">
          <p className="text-neutral-content-subtler">Check who should have access to this project, then save.</p>
          <SearchInput
            placeholder="Search by name or email"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <SegmentedControl
            aria-label="Show members"
            selectedOption={memberFilter}
            options={memberFilters}
            onChange={setMemberFilter}
            size="small"
            className="self-start"
          />
          {matches.length > 0 ? (
            <ul aria-label="Project members" className="max-h-72 overflow-auto rounded-md border border-neutral-border">
              {matches.map((member) => (
                <li
                  key={member.id}
                  className="flex flex-wrap items-center justify-between gap-tight border-b border-neutral-border px-base py-tight last:border-b-0"
                >
                  <Checkbox
                    className="min-w-0 flex-1"
                    checked={selected.has(member.id)}
                    disabled={saving}
                    label={<span className="block break-all">{member.name || member.email}</span>}
                    description={
                      member.name && (
                        <span className="block break-all text-neutral-content-subtler">{member.email}</span>
                      )
                    }
                    ariaLabel={member.email}
                    onChange={(event) => toggleMember(member.id, event.target.checked)}
                  />
                  <Badge>{member.role_label}</Badge>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-neutral-content-subtler" role="status">
              {search ? "No members in this view match your search." : "No managers or annotators have access yet."}
            </p>
          )}
        </div>
      )}
      {saveFailed && (
        <p role="alert" className="mt-base text-negative-content">
          Couldn’t save project access. Try again or reopen this window to refresh the member list.
        </p>
      )}
    </ModalWindow>
  );
};
