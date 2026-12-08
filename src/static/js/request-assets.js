(() => {
    const facility = document.getElementById("id_facility");
    const asset = document.getElementById("id_asset");
    const guidance = document.getElementById("asset-guidance");
    const optionalHelp = guidance.textContent;
    const options = Array.from(asset.options);

    function filterAssets() {
        const previous = asset.value;
        const matches = options.filter(option => !option.value || option.dataset.facility === facility.value);
        asset.replaceChildren(...matches);
        asset.value = matches.some(option => option.value === previous) ? previous : "";
        asset.disabled = matches.length === 1;
        guidance.textContent = facility.value && matches.length === 1
            ? "No equipment listed here. You can still report the problem."
            : optionalHelp;
        matches[0].text = !facility.value ? "Choose a location first"
            : matches.length === 1 ? "General location issue" : "General location issue or unlisted item";
    }

    facility.addEventListener("change", filterAssets);
    window.addEventListener("pageshow", filterAssets);
    filterAssets();
})();
