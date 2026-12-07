#pragma once
// Clean-room minimal JSON value, parser, and serializer (C++20, zero deps).

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <iomanip>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <variant>
#include <vector>

namespace shark {

struct Json {
    using Array = std::vector<Json>;
    using Object = std::map<std::string, Json>;

    std::variant<std::nullptr_t, bool, double, std::string, Array, Object> val;

    Json() : val(nullptr) {}
    Json(std::nullptr_t) : val(nullptr) {}
    Json(bool b) : val(b) {}
    Json(int i) : val(static_cast<double>(i)) {}
    Json(int64_t i) : val(static_cast<double>(i)) {}
    Json(uint32_t i) : val(static_cast<double>(i)) {}
    Json(uint64_t i) : val(static_cast<double>(i)) {}
    Json(double d) : val(d) {}
    Json(const char* s) : val(std::string(s)) {}
    Json(std::string s) : val(std::move(s)) {}
    Json(Array a) : val(std::move(a)) {}
    Json(Object o) : val(std::move(o)) {}

    bool is_null() const { return std::holds_alternative<std::nullptr_t>(val); }
    bool is_bool() const { return std::holds_alternative<bool>(val); }
    bool is_number() const { return std::holds_alternative<double>(val); }
    bool is_string() const { return std::holds_alternative<std::string>(val); }
    bool is_array() const { return std::holds_alternative<Array>(val); }
    bool is_object() const { return std::holds_alternative<Object>(val); }

    bool as_bool(bool def = false) const { return is_bool() ? std::get<bool>(val) : def; }
    double as_double(double def = 0.0) const { return is_number() ? std::get<double>(val) : def; }
    int as_int(int def = 0) const { return is_number() ? static_cast<int>(std::llround(std::get<double>(val))) : def; }
    int64_t as_i64(int64_t def = 0) const { return is_number() ? static_cast<int64_t>(std::llround(std::get<double>(val))) : def; }
    const std::string& as_string() const {
        static const std::string empty;
        return is_string() ? std::get<std::string>(val) : empty;
    }
    const Array& as_array() const {
        static const Array empty;
        return is_array() ? std::get<Array>(val) : empty;
    }
    const Object& as_object() const {
        static const Object empty;
        return is_object() ? std::get<Object>(val) : empty;
    }
    Array& mut_array() {
        if (!is_array()) val = Array{};
        return std::get<Array>(val);
    }
    Object& mut_object() {
        if (!is_object()) val = Object{};
        return std::get<Object>(val);
    }

    bool has(const std::string& k) const {
        if (!is_object()) return false;
        const auto& o = std::get<Object>(val);
        return o.find(k) != o.end();
    }

    const Json& get(const std::string& k) const {
        static const Json null_val;
        if (!is_object()) return null_val;
        const auto& o = std::get<Object>(val);
        auto it = o.find(k);
        return it != o.end() ? it->second : null_val;
    }

    Json& operator[](const std::string& k) { return mut_object()[k]; }

    static std::string escape_str(const std::string& s) {
        std::string out;
        out.reserve(s.size() + 2);
        out.push_back('"');
        for (unsigned char c : s) {
            switch (c) {
                case '"': out += "\\\""; break;
                case '\\': out += "\\\\"; break;
                case '\b': out += "\\b"; break;
                case '\f': out += "\\f"; break;
                case '\n': out += "\\n"; break;
                case '\r': out += "\\r"; break;
                case '\t': out += "\\t"; break;
                default:
                    if (c < 0x20) {
                        char buf[8];
                        std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                        out += buf;
                    } else {
                        out.push_back(static_cast<char>(c));
                    }
            }
        }
        out.push_back('"');
        return out;
    }

    std::string dump(int indent = 2, int depth = 0) const {
        std::ostringstream oss;
        if (is_null()) {
            oss << "null";
        } else if (is_bool()) {
            oss << (std::get<bool>(val) ? "true" : "false");
        } else if (is_number()) {
            double d = std::get<double>(val);
            if (!std::isfinite(d)) {
                oss << "0";
            } else if (std::fabs(d - std::round(d)) < 1e-12 && std::fabs(d) < 9e15) {
                oss << static_cast<int64_t>(std::llround(d));
            } else {
                oss << std::setprecision(9) << d;
            }
        } else if (is_string()) {
            oss << escape_str(std::get<std::string>(val));
        } else if (is_array()) {
            const auto& a = std::get<Array>(val);
            if (a.empty()) {
                oss << "[]";
            } else {
                oss << "[";
                if (indent >= 0) oss << "\n";
                for (size_t i = 0; i < a.size(); ++i) {
                    if (indent >= 0) oss << std::string((depth + 1) * indent, ' ');
                    oss << a[i].dump(indent, depth + 1);
                    if (i + 1 < a.size()) oss << ",";
                    if (indent >= 0) oss << "\n";
                }
                if (indent >= 0) oss << std::string(depth * indent, ' ');
                oss << "]";
            }
        } else if (is_object()) {
            const auto& o = std::get<Object>(val);
            if (o.empty()) {
                oss << "{}";
            } else {
                oss << "{";
                if (indent >= 0) oss << "\n";
                size_t i = 0;
                for (const auto& [k, v] : o) {
                    if (indent >= 0) oss << std::string((depth + 1) * indent, ' ');
                    oss << escape_str(k) << (indent >= 0 ? ": " : ":") << v.dump(indent, depth + 1);
                    if (++i < o.size()) oss << ",";
                    if (indent >= 0) oss << "\n";
                }
                if (indent >= 0) oss << std::string(depth * indent, ' ');
                oss << "}";
            }
        }
        return oss.str();
    }

    static Json parse(const std::string& src) {
        size_t pos = 0;
        // Skip UTF-8 BOM if present
        if (src.size() >= 3 && (uint8_t)src[0] == 0xEF && (uint8_t)src[1] == 0xBB && (uint8_t)src[2] == 0xBF) {
            pos = 3;
        }
        Json res = parse_value(src, pos);
        skip_ws(src, pos);
        return res;
    }

private:
    static void skip_ws(const std::string& s, size_t& pos) {
        while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t' || s[pos] == '\r' || s[pos] == '\n')) ++pos;
    }

    static std::string parse_string(const std::string& s, size_t& pos) {
        if (pos >= s.size() || s[pos] != '"') throw std::runtime_error("JSON: expected '\"'");
        ++pos;
        std::string out;
        while (pos < s.size()) {
            char c = s[pos++];
            if (c == '"') return out;
            if (c == '\\') {
                if (pos >= s.size()) throw std::runtime_error("JSON: truncated escape");
                char e = s[pos++];
                switch (e) {
                    case '"': out.push_back('"'); break;
                    case '\\': out.push_back('\\'); break;
                    case '/': out.push_back('/'); break;
                    case 'b': out.push_back('\b'); break;
                    case 'f': out.push_back('\f'); break;
                    case 'n': out.push_back('\n'); break;
                    case 'r': out.push_back('\r'); break;
                    case 't': out.push_back('\t'); break;
                    case 'u': {
                        if (pos + 4 > s.size()) throw std::runtime_error("JSON: bad \\u escape");
                        uint32_t cp = std::stoul(s.substr(pos, 4), nullptr, 16);
                        pos += 4;
                        if (cp < 0x80) {
                            out.push_back(static_cast<char>(cp));
                        } else if (cp < 0x800) {
                            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                        } else {
                            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                        }
                        break;
                    }
                    default: out.push_back(e); break;
                }
            } else {
                out.push_back(c);
            }
        }
        throw std::runtime_error("JSON: unterminated string");
    }

    static Json parse_value(const std::string& s, size_t& pos) {
        skip_ws(s, pos);
        if (pos >= s.size()) throw std::runtime_error("JSON: unexpected EOF");
        char c = s[pos];
        if (c == '"') return Json(parse_string(s, pos));
        if (c == '{') {
            ++pos;
            Object obj;
            skip_ws(s, pos);
            if (pos < s.size() && s[pos] == '}') { ++pos; return Json(std::move(obj)); }
            for (;;) {
                skip_ws(s, pos);
                std::string k = parse_string(s, pos);
                skip_ws(s, pos);
                if (pos >= s.size() || s[pos] != ':') throw std::runtime_error("JSON: expected ':'");
                ++pos;
                obj[std::move(k)] = parse_value(s, pos);
                skip_ws(s, pos);
                if (pos < s.size() && s[pos] == ',') { ++pos; continue; }
                if (pos < s.size() && s[pos] == '}') { ++pos; break; }
                throw std::runtime_error("JSON: expected ',' or '}'");
            }
            return Json(std::move(obj));
        }
        if (c == '[') {
            ++pos;
            Array arr;
            skip_ws(s, pos);
            if (pos < s.size() && s[pos] == ']') { ++pos; return Json(std::move(arr)); }
            for (;;) {
                arr.push_back(parse_value(s, pos));
                skip_ws(s, pos);
                if (pos < s.size() && s[pos] == ',') { ++pos; continue; }
                if (pos < s.size() && s[pos] == ']') { ++pos; break; }
                throw std::runtime_error("JSON: expected ',' or ']'");
            }
            return Json(std::move(arr));
        }
        if (s.compare(pos, 4, "true") == 0) { pos += 4; return Json(true); }
        if (s.compare(pos, 5, "false") == 0) { pos += 5; return Json(false); }
        if (s.compare(pos, 4, "null") == 0) { pos += 4; return Json(nullptr); }
        // Number
        size_t start = pos;
        if (s[pos] == '-') ++pos;
        while (pos < s.size() && (std::isdigit(static_cast<unsigned char>(s[pos])) ||
               s[pos] == '.' || s[pos] == 'e' || s[pos] == 'E' || s[pos] == '+' || s[pos] == '-')) {
            ++pos;
        }
        if (pos == start) throw std::runtime_error("JSON: unexpected token");
        return Json(std::stod(s.substr(start, pos - start)));
    }
};

} // namespace shark
