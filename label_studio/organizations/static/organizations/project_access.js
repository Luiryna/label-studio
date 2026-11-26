(() => {
	const picker = document.querySelector("[data-project-picker]");
	if (!picker) return;

	const projects = Array.from(
		picker.querySelectorAll("[data-project-option]"),
		(row) => ({
			row,
			checkbox: row.querySelector('input[type="checkbox"]'),
			title: row
				.querySelector("span")
				.textContent.normalize("NFC")
				.toLocaleLowerCase(),
		}),
	);
	if (projects.length === 0) return;

	const search = picker.querySelector("[data-project-search]");
	const filters = Array.from(picker.querySelectorAll("[data-project-filter]"));
	const selectPage = picker.querySelector("[data-select-page]");
	const list = picker.querySelector("[data-project-list]");
	const empty = picker.querySelector("[data-picker-empty]");
	const count = picker.querySelector("[data-selection-count]");
	const footer = picker.querySelector("[data-picker-footer]");
	const range = picker.querySelector("[data-picker-range]");
	const previous = picker.querySelector("[data-prev-page]");
	const next = picker.querySelector("[data-next-page]");
	const pageSize = 12;
	let filter = "all";
	let page = 0;
	let visible = [];

	function render({ resetScroll = false } = {}) {
		const query = search.value.trim().normalize("NFC").toLocaleLowerCase();
		const terms = query ? query.split(/\s+/) : [];
		const matches = projects.filter(({ title, checkbox }) => {
			if (filter !== "all" && checkbox.checked !== (filter === "selected"))
				return false;
			return terms.every((term) => title.includes(term));
		});
		const pageCount = Math.ceil(matches.length / pageSize);
		page = Math.min(page, Math.max(0, pageCount - 1));
		const start = page * pageSize;
		const onPage = matches.slice(start, start + pageSize);
		const currentPage = new Set(onPage);
		for (const project of visible) {
			if (!currentPage.has(project)) project.row.hidden = true;
		}
		for (const project of onPage) project.row.hidden = false;
		visible = onPage;

		const selectedCount = projects.filter(
			({ checkbox }) => checkbox.checked,
		).length;
		count.textContent = `${selectedCount} selected`;
		selectPage.disabled = visible.length === 0;
		selectPage.textContent =
			visible.length > 0 && visible.every(({ checkbox }) => checkbox.checked)
				? "Clear this page"
				: "Select this page";
		list.hidden = matches.length === 0;
		empty.hidden = matches.length > 0;
		if (!empty.hidden) {
			empty.textContent = query
				? "No projects match your search."
				: filter === "selected"
					? "No projects selected."
					: "All projects are selected.";
		}
		footer.hidden = matches.length === 0;
		range.textContent = `${start + 1}–${start + visible.length} of ${matches.length}`;
		previous.disabled = page === 0;
		next.disabled = page + 1 >= pageCount;
		if (resetScroll) list.scrollTop = 0;
	}

	search.addEventListener("input", () => {
		page = 0;
		render({ resetScroll: true });
	});
	search.addEventListener("keydown", (event) => {
		if (event.key === "Enter") event.preventDefault();
	});

	for (const button of filters) {
		button.addEventListener("click", () => {
			filter = button.dataset.projectFilter;
			for (const item of filters)
				item.setAttribute("aria-pressed", String(item === button));
			page = 0;
			render({ resetScroll: true });
		});
	}

	function setPage(offset, button) {
		page += offset;
		render({ resetScroll: true });
		if (button.disabled) (offset > 0 ? previous : next).focus();
	}

	previous.addEventListener("click", () => setPage(-1, previous));
	next.addEventListener("click", () => setPage(1, next));

	selectPage.addEventListener("click", () => {
		const checked = visible.some(({ checkbox }) => !checkbox.checked);
		for (const { checkbox } of visible) checkbox.checked = checked;
		render();
		if (selectPage.disabled) search.focus();
	});

	list.addEventListener("change", (event) => {
		const index = visible.findIndex(
			({ checkbox }) => checkbox === event.target,
		);
		if (index === -1) return;
		const option = visible[index];
		const hadFocus = document.activeElement === option.checkbox;
		render();
		if (hadFocus && option.row.hidden) {
			(
				visible[Math.min(index, visible.length - 1)]?.checkbox ?? search
			).focus();
		}
	});

	picker.form.addEventListener("formdata", ({ formData }) => {
		const name = projects[0].checkbox.name;
		const selected = projects
			.filter(({ checkbox }) => checkbox.checked)
			.map(({ checkbox }) => checkbox.value);
		formData.delete(name);
		formData.set(`${name}_selection`, selected.join(","));
	});

	for (const { row } of projects) row.hidden = true;
	picker.querySelector("[data-picker-toolbar]").hidden = false;
	count.hidden = false;
	render();
})();
