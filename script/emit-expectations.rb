#!/usr/bin/env ruby
# frozen_string_literal: true

# The pdfrb oracle: read every fixture and emit expectations/manifest.json.
#
# pdfrb is the reference implementation for the PDF suite; whatever it
# observes becomes the expectation that every other consumer must match.
# The oracle drives the Source layer directly (header reader, trailer
# reader, xref table reader) so broken structure surfaces as a typed
# parse error instead of hiding behind the lazy document facade.
#
# Run from the repository root:  ruby script/emit-expectations.rb

require "pdfrb"
require "stringio"
require "json"
require "digest"

# The documented consumer walk: locate startxref near EOF, locate the
# xref keyword with pdfrb's drift tolerance, read the table, then follow
# the /Prev chain merging earlier revisions (earlier entries fill gaps;
# the latest revision keeps precedence) — mirroring
# Document#load_xref_and_trailer.
def observe(bytes)
  io = StringIO.new(bytes)
  version = Pdfrb::Source::HeaderReader.read(io)
  sxref = Pdfrb::Source::TrailerReader.startxref_offset(io)
  raise Pdfrb::ParseError, "missing startxref" unless sxref

  keyword = find_xref_keyword(io, sxref)
  raise Pdfrb::ParseError, "cannot locate xref at #{sxref}" unless keyword

  xref = Pdfrb::Source::XrefTableReader.read(io, keyword)
  trailer = read_trailer_dict(io)
  prev = trailer && trailer[:Prev]
  while prev.is_a?(Integer)
    keyword = find_xref_keyword(io, prev)
    break unless keyword

    earlier = Pdfrb::Source::XrefTableReader.read(io, keyword)
    earlier_trailer = read_trailer_dict(io)
    xref = merge_gaps(xref, earlier)
    trailer = earlier_trailer
    prev = trailer && trailer[:Prev]
  end
  [version, xref]
end

# Earlier revisions fill gaps; existing keys keep the latest value.
def merge_gaps(latest, earlier)
  earlier.entries.each do |oid, entry|
    latest.entries[oid] = entry unless latest.entries.key?(oid)
  end
  latest
end

# After XrefTableReader consumed the table, the trailer dictionary is
# the next value in the stream.
def read_trailer_dict(io)
  parser = Pdfrb::Source::Parser.new(Pdfrb::Source::Tokenizer.new(io))
  dict = parser.parse_dict
  dict.is_a?(Hash) ? dict : nil
rescue StandardError
  nil
end

# Mirrors the drift tolerance pdfrb applies in Document#find_xref_keyword:
# the exact offset first, then a backwards search for a newline-anchored
# `xref` so the `xref` inside `startxref` never matches.
def find_xref_keyword(io, offset)
  io.seek(offset, IO::SEEK_SET)
  return offset if io.gets&.strip == "xref"

  search = [offset - 2048, 0].max
  io.seek(search, IO::SEEK_SET)
  chunk = io.read(offset - search + 10)
  if (pos = chunk.rindex("\nxref\n"))
    return search + pos + 1
  end
  if (pos = chunk.rindex("xref\n"))
    return search + pos unless pos > 4 && chunk.byteslice(pos - 4, 5) == "start"
  end
  nil
end

root = File.expand_path("..", __dir__)
corpus = File.join(root, "corpus")

manifest = {
  "schema" => 1,
  "suite" => "pdf-testsuite",
  "oracle" => { "gem" => "pdfrb", "version" => Pdfrb::VERSION },
  "corpus" => {},
}

Dir.glob("#{corpus}/**/*.pdf").sort.each do |path|
  relative = path.delete_prefix("#{corpus}/")
  bytes = File.binread(path)
  entry = {
    "sha256" => Digest::SHA256.file(path).hexdigest,
    "size" => bytes.bytesize,
  }

  begin
    version, xref = observe(bytes)
    entry["status"] = "ok"
    entry["version"] = version
    entry["xref_entries"] = xref.entries.size
  rescue StandardError => e
    entry["status"] = "error"
    entry["error_class"] = e.class.name.split("::").last
    entry["error_message"] = e.message
  end

  manifest["corpus"][relative] = entry
end

File.write(File.join(root, "expectations", "manifest.json"),
           JSON.pretty_generate(manifest) + "\n")
puts "wrote expectations for #{manifest['corpus'].size} fixtures"
