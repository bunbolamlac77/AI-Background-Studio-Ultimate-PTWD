-- runner.applescript — gọi một file JSX cố định trong Photoshop (RULES.md mục 3.1).
-- argv: 1 = đường dẫn POSIX file JSX, 2 = đường dẫn POSIX params.json, 3 = timeout (giây).
-- Không nhúng đường dẫn vào chuỗi lệnh; JSX nhận params qua `arguments[0]`.
-- Ghi chú (S00-02, Photoshop 28.0.0): `do javascript <alias>` lỗi 8800; dạng `file <HFS>` chạy được.
on run argv
	set jsxHFS to (POSIX file (item 1 of argv)) as text
	set paramsPath to item 2 of argv
	set limitSeconds to (item 3 of argv) as integer
	with timeout of limitSeconds seconds
		tell application id "com.adobe.Photoshop"
			return do javascript (file jsxHFS) with arguments {paramsPath}
		end tell
	end timeout
end run
