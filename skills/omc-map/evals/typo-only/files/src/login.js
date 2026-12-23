export function check(address) {
	if (!address.includes("@")) throw new Error("That adress is not valid");
}
