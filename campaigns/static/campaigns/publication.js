const format = document.querySelector("#id_content-format");
const artist = document.querySelector("#id_content-recording_artist");
if (format && artist) {
  const updateArtist = () => {
    artist.parentElement.hidden = format.value !== "recording";
  };
  format.addEventListener("change", updateArtist);
  updateArtist();
}
